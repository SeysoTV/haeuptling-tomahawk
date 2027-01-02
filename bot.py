import asyncio
from datetime import datetime, time, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
import re
import sqlite3
import threading
import discord
from discord import app_commands
from discord.ext import commands, tasks

# ==========================================
# EINSTELLUNGEN FÜR DIE NADEHI
# ==========================================
LAGERFEUER_KANAL_ID = 1587226172389982249  # Kanal für Versammlungen / Appelle
FRAGE_KANAL_ID = 1587226598187475126  # Kanal für Fragen über Apachen / Ndé
AKTEN_ARCHIV_KANAL_ID = 1587226806090731561  # Kanal für Stammesakten
TICKET_LOG_KANAL_ID = 1587239871989284874  # Kanal für Ticket-Meldungen
WILLKOMMEN_KANAL_ID = 1586849225398947901  # Kanal für Willkommensnachrichten
STORY_ARCHIV_KANAL_ID = 123456789012345678  # Kanal für Charakter-Stories (bei Bedarf anpassen)

ROLLE_NADEHI = "Nadehi"
ROLLE_STAMMESRAT = "Stammesrat"

DB_PATH = os.getenv("DB_PATH", "nadehi.db")


# ==========================================
# DATENBANK (SQLite)
# ==========================================
def get_conn():
  return sqlite3.connect(DB_PATH)


def init_db():
  conn = get_conn()
  c = conn.cursor()
  c.execute("""
        CREATE TABLE IF NOT EXISTS vorrat (
            name TEXT PRIMARY KEY,
            menge INTEGER,
            min_menge INTEGER
        )
    """)
  c.execute("""
        CREATE TABLE IF NOT EXISTS reisen (
            user_id TEXT PRIMARY KEY,
            username TEXT,
            zeitraum TEXT,
            grund TEXT
        )
    """)
  c.execute("""
        CREATE TABLE IF NOT EXISTS stammesakten (
            user_id TEXT PRIMARY KEY,
            username TEXT,
            stammesname TEXT,
            rolle TEXT,
            taten TEXT,
            notizen TEXT,
            message_id INTEGER
        )
    """)
  c.execute("""
        CREATE TABLE IF NOT EXISTS char_stories (
            user_id TEXT PRIMARY KEY,
            username TEXT,
            char_name TEXT,
            herkunft TEXT,
            geschichte TEXT,
            staerken_schwaechen TEXT,
            ziel TEXT,
            message_id INTEGER
        )
    """)
  c.execute("""
        CREATE TABLE IF NOT EXISTS woerterbuch (
            begriff TEXT PRIMARY KEY,
            kategorie TEXT,
            erklaerung TEXT,
            autor TEXT
        )
    """)
  c.execute("""
        CREATE TABLE IF NOT EXISTS live_messages (
            key_name TEXT PRIMARY KEY,
            channel_id INTEGER,
            message_id INTEGER
        )
    """)
  conn.commit()
  conn.close()


init_db()


def save_live_message(key_name: str, channel_id: int, message_id: int):
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "REPLACE INTO live_messages (key_name, channel_id, message_id) VALUES (?, ?, ?)",
      (key_name, channel_id, message_id),
  )
  conn.commit()
  conn.close()


def get_live_message_ref(key_name: str):
  conn = get_conn()
  c = conn.cursor()
  c.execute("SELECT channel_id, message_id FROM live_messages WHERE key_name = ?", (key_name,))
  row = c.fetchone()
  conn.close()
  return row


# ==========================================
# BASIS-WISSENSDATENBANK: APACHEN / NDÉ / NADEHI
# ==========================================
APACHEN_WISSEN = {
    "name": (
        "**Name & Bedeutung (Ndé / Nadehi)**\n"
        "Die Apachen nennen sich selbst **Ndé** (regional auch *Ndee* oder *Indé*) – „das Volk“ oder „die Menschen“. "
        "Der Begriff *Apache* stammt von Nachbarvölkern und spanischen Chronisten. Die **Nadehi** sind unsere RedM-Interpretation mit Fokus auf Ehre, Zusammenhalt und Naturkunde."
    ),
    "mais_dijin": (
        "**Maismehl, Dijin & Nahrung**\n"
        "In der Kultur der Ndé spielte **Maismehl** eine wichtige Rolle – sowohl als Alltagsnahrung (z. B. Fladen, Brei oder geröstetes Mehl auf Reisen) als auch in zeremoniellen Zusammenhängen. "
        "Dazu kamen Wildfleisch, Trockenfleisch, Eicheln, Nüsse, Beeren, Kakteenfrüchte und wilde Wurzeln."
    ),
    "agave_mescal": (
        "**Agave, Mescal & Pflanzenkunde**\n"
        "Die **Agave** war ein Überlebensschatz: Aus dem Herzen ließ sich Nahrung gewinnen, aus Fasern Seile und Sandalen flechten, und die Blätter dienten als Werkhilfe. "
        "Wissen über Wasserstellen, Heilkräuter und giftige Pflanzen trennte erfahrene Kundschafter von Neulingen."
    ),
    "natur": (
        "**Natur, Spurenlesen & Orientierung**\n"
        "Die Ndé lasen Landschaften wie ein Buch: Felsformen, Windrichtung, Vogelrufe, Bodenabdrücke und Sternbilder. "
        "Im RedM-RP heißt das: nicht blind reinrennen, sondern Höhenlagen nutzen, Schatten suchen und Rückzugswege kennen."
    ),
    "alltag_rollen": (
        "**Alltag, Jagd & Rollen im Stamm**\n"
        "Überleben war Gemeinschaftsarbeit: Jagd, Spähen, Verteidigung, Vorratsverarbeitung, Leder- und Korbflechterei sowie Heilkunde griffen ineinander. "
        "Frauen hatten großen Einfluss auf Familie, Besitz, Hausrat und teils auch Ratsentscheidungen."
    ),
    "koerbe_handwerk": (
        "**Körbe, Leder & Handwerk**\n"
        "Geflochtene Körbe (u. a. aus Weide, Sumach oder Pappel) waren robust genug für Wasser- und Sammelarbeit. "
        "Lederarbeiten, Knochenschmuck und einfache Werkzeuge wurden nach Nutzen und Haltbarkeit gefertigt."
    ),
    "wohnen": (
        "**Wohnen (Wickiup / Gowa)**\n"
        "Typisch für viele Apachen-Gruppen waren **Wickiups** (*Gowa*): kuppelförmige Unterstände aus gebogenen Ästen, gedeckt mit Gras, Zweigen, Schilf oder Fellen."
    ),
    "pferde_waffen": (
        "**Pferde, Kundschafter & Waffen (Tomahawk)**\n"
        "Ab dem Kontakt mit Pferden wurden Apachen zu extrem mobilen Reitern und Plänklern. "
        "Ein **Tomahawk** ist im historischen Kontext eher ein Handels- und Mehrzweckbeil, wird im RP aber oft als Symbol- oder Zweitname genutzt."
    ),
    "taenze": (
        "**Tänze, Musik & Geisterwelt**\n"
        "Gesänge, Trommeln, Flöten und die einsaitige Apache-Violine begleiteten Feste und Heilungsrituale. "
        "Die **Gaan- / Berggeister-Tänze** stehen für Schutz, Ordnung und Gleichgewicht."
    ),
    "geschichte": (
        "**Geschichte & Persönlichkeiten**\n"
        "Die Ndé lebten in dezentralen Gruppen und Familienverbänden. Historisch bekannt sind u. a. **Mangas Coloradas**, **Cochise**, **Victorio** und **Geronimo**."
    ),
    "rp": (
        "**Tipps für gutes Nadehi-RP in RedM**\n"
        "• **Konkrete Fragen stellen:** Nutze `/begriff_neu`, um euer eigenes Stammes-Wörterbuch zu pflegen.\n"
        "• **Ressourcen ausspielen:** Wer Vorrat entnimmt, trägt ihn ein.\n"
        "• **Charakter-Tiefe:** Nutze `/storypanel`, um die Geschichte deines Charakters für alle sichtbar zu machen."
    ),
}

TOPIC_PATTERNS = {
    "mais_dijin": [r"\bmais\w*", r"\bmehl\w*", r"\bdijin\w*", r"\bbrot\w*", r"\bbrei\w*", r"\bessen\w*", r"\bnahrung\w*", r"\bproviant\w*", r"\bkorn\w*"],
    "agave_mescal": [r"\bagav\w*", r"\bmescal\w*", r"\bkaktee?\w*", r"\bheil\w*", r"\bpflanz\w*", r"\bkräuter?\w*"],
    "koerbe_handwerk": [r"\bkorb\w*", r"\bkörb\w*", r"\bflecht\w*", r"\bleder\w*", r"\bhandwerk\w*", r"\bwerkzeug\w*"],
    "wohnen": [r"\bwickiup\w*", r"\bgowa\w*", r"\bhütt\w*", r"\bwohn\w*", r"\btipi\w*", r"\blager\w*"],
    "pferde_waffen": [r"\bpferd\w*", r"\breit\w*", r"\btomahawk\w*", r"\bwaffe\w*", r"\bbogen\w*", r"\bpfeil\w*", r"\bkundschaft\w*"],
    "taenze": [r"\btanz\w*", r"\btänz\w*", r"\bgaan\w*", r"\bgeist\w*", r"\bmusik\w*", r"\bvioline?\w*", r"\btrommel\w*", r"\bflöt\w*", r"\bzeremon\w*"],
    "geschichte": [r"\bgeschicht\w*", r"\bgeronimo\w*", r"\bcochise\w*", r"\bmangas\w*", r"\bvictorio\w*", r"\bkrieg\w*", r"\bfrieden\w*"],
    "alltag_rollen": [r"\balltag\w*", r"\bjagd\w*", r"\bjag\w*", r"\bfrau\w*", r"\bmann\w*", r"\bmänner\w*", r"\bfrauen\w*", r"\brolle\w*", r"\brat\w*"],
    "natur": [r"\bnatur\w*", r"\bspur\w*", r"\bsterne?\w*", r"\borientier\w*", r"\bwüst\w*", r"\bberg\w*", r"\bwasser\w*"],
    "name": [r"\bndé\w*", r"\bnde\w*", r"\bnadehi\w*", r"\bapache\w*", r"\bbedeut\w*", r"\bname\w*"],
    "rp": [r"\bredm\w*", r"\brp\w*", r"\bregel\w*", r"\btipp\w*", r"\bspiel\w*"],
}


def find_custom_woerterbuch_hits(text: str):
  text_low = text.lower()
  conn = get_conn()
  c = conn.cursor()
  c.execute("SELECT begriff, kategorie, erklaerung FROM woerterbuch")
  rows = c.fetchall()
  conn.close()

  hits = []
  for begriff, kategorie, erklaerung in rows:
    if begriff.lower() in text_low:
      kat = f" *({kategorie})*" if kategorie else ""
      hits.append(f"**📖 {begriff}**{kat}\n{erklaerung}")
  return hits


def build_frage_antwort(frage_text: str) -> str:
  custom_hits = find_custom_woerterbuch_hits(frage_text)

  text_low = frage_text.lower().strip()
  scores = {}
  for topic, patterns in TOPIC_PATTERNS.items():
    score = sum(1 for pat in patterns if re.search(pat, text_low))
    if score > 0:
      scores[topic] = score

  ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
  base_hits = [APACHEN_WISSEN[k] for k, _ in ranked[:2]]

  combined = custom_hits[:2] + base_hits
  if combined:
    return "\n\n".join(combined[:3])

  return (
      f"Howgh – zu **„{frage_text[:120]}“** habe ich noch keinen Eintrag.\n"
      "Ihr könnt mir neue Begriffe (wie *Dijin*, Orte oder Stammeswörter) jederzeit mit **`/begriff_neu`** beibringen!\n"
      "Oder nutze **`/wissenpanel`** / **`/woerterbuch`** zum Nachschlagen."
  )


# ==========================================
# EMBED HELFER & LIVE-UPDATES
# ==========================================
def get_vorrat_embed():
  conn = get_conn()
  c = conn.cursor()
  c.execute("SELECT name, menge, min_menge FROM vorrat ORDER BY name ASC")
  rows = c.fetchall()
  conn.close()

  embed = discord.Embed(
      title="🏹 Vorratslager der Nadehi",
      description="Aktuelle Vorräte des Stammes (aktualisiert sich automatisch).\n\n",
      color=discord.Color.from_rgb(139, 69, 19),
  )
  if not rows:
    embed.description += "Das Vorratslager ist derzeit leer."
  else:
    lines = []
    for name, menge, min_menge in rows:
      warn = " ⚠️ *(wenig Vorrat!)*" if menge < min_menge else ""
      lines.append(f"• **{name}:** {menge} Stk.{warn}")
    embed.description += "\n".join(lines)

  embed.set_footer(text=f"Häuptling Tomahawk • Stand: {datetime.now().strftime('%d.%m.%Y %H:%M')}")
  return embed


def get_reisen_embed():
  conn = get_conn()
  c = conn.cursor()
  c.execute("SELECT username, zeitraum, grund FROM reisen ORDER BY username ASC")
  rows = c.fetchall()
  conn.close()

  embed = discord.Embed(
      title="🐎 Mitglieder auf weiter Reise / Jagd",
      color=discord.Color.from_rgb(160, 82, 45),
  )
  if not rows:
    embed.description = "Alle Mitglieder der Nadehi sind derzeit im Lager anwesend."
  else:
    embed.description = "\n".join(
        [f"• **{u}** | Zeitraum: *{z}* | Grund: *{g}*" for u, z, g in rows]
    )
  embed.set_footer(text="Rat der Nadehi")
  return embed


def build_stammesakte_embed(member: discord.Member, stammesname: str, rolle: str, taten: str, notizen: str, bearbeiter: str):
  embed = discord.Embed(
      title=f"🪶 Stammesakte: {stammesname or member.display_name}",
      color=discord.Color.from_rgb(120, 60, 30),
  )
  embed.set_thumbnail(url=member.display_avatar.url)
  embed.add_field(name="👤 Mitglied", value=member.mention, inline=True)
  embed.add_field(name="🪶 Stammesname", value=stammesname or "—", inline=True)
  embed.add_field(name="🏹 Rolle im Stamm", value=rolle or "Unbekannt", inline=True)
  embed.add_field(name="🔥 Taten & Ehrungen", value=taten or "Keine Einträge", inline=False)
  embed.add_field(name="📜 Notizen", value=notizen or "Keine Notizen", inline=False)
  embed.set_footer(text=f"Aktualisiert von {bearbeiter} • {datetime.now().strftime('%d.%m.%Y %H:%M')}")
  return embed


def build_char_story_embed(member: discord.Member, char_name: str, herkunft: str, geschichte: str, staerken_schwaechen: str, ziel: str):
  embed = discord.Embed(
      title=f"📜 Charakter-Geschichte: {char_name or member.display_name}",
      color=discord.Color.from_rgb(150, 90, 45),
  )
  embed.set_thumbnail(url=member.display_avatar.url)
  embed.add_field(name="👤 Spieler", value=member.mention, inline=True)
  embed.add_field(name="🏕️ Herkunft / Clan", value=herkunft or "Unbekannt", inline=True)
  embed.add_field(name="📖 Hintergrundgeschichte", value=geschichte or "Keine Geschichte eingetragen.", inline=False)
  embed.add_field(name="⚖️ Stärken & Schwächen", value=staerken_schwaechen or "—", inline=False)
  embed.add_field(name="🎯 Ziel / Weg im Stamm", value=ziel or "—", inline=False)
  embed.set_footer(text=f"Chronik der Nadehi • {datetime.now().strftime('%d.%m.%Y %H:%M')}")
  return embed


async def sync_live_message(bot_instance: commands.Bot, key_name: str, embed: discord.Embed):
  ref = get_live_message_ref(key_name)
  if not ref:
    return
  channel_id, message_id = ref
  channel = bot_instance.get_channel(channel_id)
  if not channel:
    try:
      channel = await bot_instance.fetch_channel(channel_id)
    except Exception:
      return
  try:
    msg = await channel.fetch_message(message_id)
    await msg.edit(embed=embed)
  except Exception:
    pass


# ==========================================
# ROLLEN-UMFRAGE (MITGLIEDER ZUM ANKREUZEN)
# ==========================================
class RollenUmfrageData:
  def __init__(self, titel: str, beschreibung: str, max_auswahl: int = 1):
    self.titel = titel
    self.beschreibung = beschreibung
    self.max_auswahl = max_auswahl
    self.stimmen = {}

  def build_embed(self, guild: discord.Guild):
    zaehler = {}
    for gewaehlte_liste in self.stimmen.values():
      for uid in gewaehlte_liste:
        zaehler[uid] = zaehler.get(uid, 0) + 1

    sortiert = sorted(zaehler.items(), key=lambda x: x[1], reverse=True)

    embed = discord.Embed(
        title=f"📊 Umfrage: {self.titel}",
        description=f"{self.beschreibung}\n\n*Wähle unten im Menü bis zu **{self.max_auswahl}** Person(en) aus.*",
        color=discord.Color.from_rgb(184, 134, 11),
    )

    if not sortiert:
      embed.add_field(name="Aktueller Stand", value="Noch keine Stimmen abgegeben.", inline=False)
    else:
      zeilen = []
      for uid, anzahl in sortiert:
        member = guild.get_member(uid)
        name = member.display_name if member else f"Unbekannt ({uid})"
        balken = "🟦" * min(anzahl, 10)
        zeilen.append(f"• **{name}**: **{anzahl}** Stimme(n) {balken}")
      embed.add_field(
          name=f"Abgegebene Stimmen ({len(self.stimmen)} Wähler)",
          value="\n".join(zeilen)[:1024],
          inline=False,
      )

    embed.set_footer(text="Häuptling Tomahawk • Du kannst deine Stimme jederzeit ändern.")
    return embed


class RollenUmfrageView(discord.ui.View):
  def __init__(self, data: RollenUmfrageData):
    super().__init__(timeout=None)
    self.data = data

    self.user_select = discord.ui.UserSelect(
        placeholder="Wähle ein oder mehrere Mitglieder aus...",
        min_values=1,
        max_values=data.max_auswahl,
    )
    self.user_select.callback = self.on_select
    self.add_item(self.user_select)

  async def on_select(self, interaction: discord.Interaction):
    gewaehlte_ids = [u.id for u in self.user_select.values]
    self.data.stimmen[interaction.user.id] = gewaehlte_ids

    await interaction.message.edit(embed=self.data.build_embed(interaction.guild))
    namen = ", ".join([u.display_name for u in self.user_select.values])
    await interaction.response.send_message(f"✅ Deine Stimme für **{namen}** wurde gezählt!", ephemeral=True)


# ==========================================
# MODALS & VIEWS: CHARAKTER-STORY
# ==========================================
class CharStoryModal(discord.ui.Modal, title="Meine Charakter-Geschichte"):
  def __init__(self, char_name="", herkunft="", geschichte="", staerken_schwaechen="", ziel=""):
    super().__init__()
    self.c_name = discord.ui.TextInput(label="Charaktername", placeholder="z. B. Grauer Wolf", default=char_name, max_length=80)
    self.c_herkunft = discord.ui.TextInput(label="Herkunft / Clan", placeholder="z. B. Südliche Berge / Mescalero", default=herkunft, required=False, max_length=120)
    self.c_geschichte = discord.ui.TextInput(
        label="Hintergrundgeschichte",
        style=discord.TextStyle.paragraph,
        placeholder="Wie bist du aufgewachsen? Was hat dich zu den Nadehi geführt?",
        default=geschichte,
        max_length=1000,
    )
    self.c_staerken = discord.ui.TextInput(
        label="Stärken & Schwächen",
        style=discord.TextStyle.paragraph,
        placeholder="z. B. Stärke: Spurenlesen | Schwäche: Sturköpfig",
        default=staerken_schwaechen,
        required=False,
        max_length=400,
    )
    self.c_ziel = discord.ui.TextInput(
        label="Ziel / Weg im Stamm",
        placeholder="z. B. Bester Heiler werden, den Stamm schützen...",
        default=ziel,
        required=False,
        max_length=300,
    )
    self.add_item(self.c_name)
    self.add_item(self.c_herkunft)
    self.add_item(self.c_geschichte)
    self.add_item(self.c_staerken)
    self.add_item(self.c_ziel)

  async def on_submit(self, interaction: discord.Interaction):
    uid = str(interaction.user.id)
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT message_id FROM char_stories WHERE user_id = ?", (uid,))
    row = c.fetchone()
    msg_id = row[0] if row else None
    new_msg_id = msg_id

    embed = build_char_story_embed(
        interaction.user,
        self.c_name.value,
        self.c_herkunft.value,
        self.c_geschichte.value,
        self.c_staerken.value,
        self.c_ziel.value,
    )

    archiv = interaction.guild.get_channel(STORY_ARCHIV_KANAL_ID)
    if archiv:
      if msg_id:
        try:
          old_msg = await archiv.fetch_message(msg_id)
          await old_msg.edit(embed=embed)
        except Exception:
          sent = await archiv.send(embed=embed)
          new_msg_id = sent.id
      else:
        sent = await archiv.send(embed=embed)
        new_msg_id = sent.id

    c.execute(
        """
        REPLACE INTO char_stories (user_id, username, char_name, herkunft, geschichte, staerken_schwaechen, ziel, message_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (uid, interaction.user.display_name, self.c_name.value, self.c_herkunft.value, self.c_geschichte.value, self.c_staerken.value, self.c_ziel.value, new_msg_id),
    )
    conn.commit()
    conn.close()

    await interaction.response.send_message(f"✅ Deine Charakter-Story für **{self.c_name.value}** wurde gespeichert!", ephemeral=True)


class StoryReadSelectView(discord.ui.View):
  def __init__(self):
    super().__init__(timeout=60)

  @discord.ui.select(cls=discord.ui.UserSelect, placeholder="Wessen Geschichte möchtest du lesen?")
  async def pick(self, interaction: discord.Interaction, select: discord.ui.UserSelect):
    member = select.values[0]
    if not isinstance(member, discord.Member):
      member = await interaction.guild.fetch_member(member.id)

    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT char_name, herkunft, geschichte, staerken_schwaechen, ziel FROM char_stories WHERE user_id = ?", (str(member.id),))
    row = c.fetchone()
    conn.close()

    if not row:
      await interaction.response.send_message("❌ Dieses Mitglied hat noch keine Charakter-Story hinterlegt.", ephemeral=True)
      return

    await interaction.response.send_message(embed=build_char_story_embed(member, *row), ephemeral=True)


class StoryPanelView(discord.ui.View):
  def __init__(self):
    super().__init__(timeout=None)

  @discord.ui.button(label="Eigene Story schreiben / ändern", style=discord.ButtonStyle.primary, emoji="📜", custom_id="nadehi_story_edit")
  async def edit_story(self, interaction: discord.Interaction, button: discord.ui.Button):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT char_name, herkunft, geschichte, staerken_schwaechen, ziel FROM char_stories WHERE user_id = ?", (str(interaction.user.id),))
    row = c.fetchone()
    conn.close()
    await interaction.response.send_modal(CharStoryModal(*(row if row else ("", "", "", "", ""))))

  @discord.ui.button(label="Story eines Mitglieds lesen", style=discord.ButtonStyle.secondary, emoji="🔍", custom_id="nadehi_story_read")
  async def read_story(self, interaction: discord.Interaction, button: discord.ui.Button):
    await interaction.response.send_message("Wähle das Mitglied:", view=StoryReadSelectView(), ephemeral=True)


# ==========================================
# MODALS & VIEWS: WISSENSPANEL
# ==========================================
class WissenSelect(discord.ui.Select):
  def __init__(self):
    options = [
        discord.SelectOption(label="Name & Bedeutung (Ndé)", value="name", emoji="🪶"),
        discord.SelectOption(label="Maismehl, Dijin & Nahrung", value="mais_dijin", emoji="🌽"),
        discord.SelectOption(label="Agave, Mescal & Heilpflanzen", value="agave_mescal", emoji="🌵"),
        discord.SelectOption(label="Körbe, Leder & Handwerk", value="koerbe_handwerk", emoji="🧺"),
        discord.SelectOption(label="Wohnen (Wickiup / Gowa)", value="wohnen", emoji="⛺"),
        discord.SelectOption(label="Pferde, Tomahawk & Jagd", value="pferde_waffen", emoji="🐎"),
        discord.SelectOption(label="Tänze, Musik & Geister", value="taenze", emoji="🔥"),
        discord.SelectOption(label="Geschichte der Apachen", value="geschichte", emoji="📜"),
        discord.SelectOption(label="Tipps für Nadehi-RP", value="rp", emoji="🏹"),
    ]
    super().__init__(placeholder="Wähle ein Thema über die Apachen/Ndé...", options=options, custom_id="select_apache_wissen")

  async def callback(self, interaction: discord.Interaction):
    antwort = APACHEN_WISSEN[self.values[0]]
    embed = discord.Embed(
        title="🪶 Häuptling Tomahawk spricht",
        description=antwort,
        color=discord.Color.from_rgb(139, 69, 19),
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)


class WissenPanelView(discord.ui.View):
  def __init__(self):
    super().__init__(timeout=None)
    self.add_item(WissenSelect())


# ==========================================
# MODALS & VIEWS: VORRATSLAGER
# ==========================================
class VorratModal(discord.ui.Modal):
  def __init__(self, mode: str):
    super().__init__(title="Vorrat einlagern" if mode == "add" else "Vorrat entnehmen")
    self.mode = mode
    self.name_in = discord.ui.TextInput(label="Gegenstand", placeholder="z. B. Maismehl, Dijin, Pfeile, Felle")
    self.menge_in = discord.ui.TextInput(label="Menge", placeholder="z. B. 10")
    self.min_in = discord.ui.TextInput(label="Mindestbestand (optional)", placeholder="z. B. 5", required=False)
    self.add_item(self.name_in)
    self.add_item(self.menge_in)
    if mode == "add":
      self.add_item(self.min_in)

  async def on_submit(self, interaction: discord.Interaction):
    try:
      qty = int(self.menge_in.value.strip())
      if qty <= 0:
        raise ValueError
    except ValueError:
      await interaction.response.send_message("❌ Bitte gib eine gültige positive Zahl ein.", ephemeral=True)
      return

    min_qty = 5
    if self.mode == "add" and self.min_in.value.strip():
      try:
        min_qty = max(0, int(self.min_in.value.strip()))
      except ValueError:
        await interaction.response.send_message("❌ Mindestbestand muss eine Zahl sein.", ephemeral=True)
        return

    item = self.name_in.value.strip()
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT menge, min_menge FROM vorrat WHERE LOWER(name) = LOWER(?)", (item,))
    row = c.fetchone()

    if self.mode == "add":
      if row:
        new_min = min_qty if self.min_in.value.strip() else row[1]
        c.execute("UPDATE vorrat SET menge = ?, min_menge = ? WHERE LOWER(name) = LOWER(?)", (row[0] + qty, new_min, item))
      else:
        c.execute("INSERT INTO vorrat (name, menge, min_menge) VALUES (?, ?, ?)", (item, qty, min_qty))
      msg = f"✅ **{qty}x {item}** wurden ins Stammeslager gelegt."
    else:
      if not row or row[0] < qty:
        conn.close()
        await interaction.response.send_message("❌ Nicht genug Vorrat vorhanden!", ephemeral=True)
        return
      c.execute("UPDATE vorrat SET menge = ? WHERE LOWER(name) = LOWER(?)", (row[0] - qty, item))
      msg = f"🏹 **{qty}x {item}** wurden aus dem Lager entnommen."

    conn.commit()
    conn.close()

    await sync_live_message(interaction.client, "vorrat", get_vorrat_embed())
    await interaction.response.send_message(msg, ephemeral=True)


class VorratPanelView(discord.ui.View):
  def __init__(self):
    super().__init__(timeout=None)

  @discord.ui.button(label="Einlagern", style=discord.ButtonStyle.green, emoji="📥", custom_id="nadehi_vorrat_add")
  async def add_item(self, interaction: discord.Interaction, button: discord.ui.Button):
    await interaction.response.send_modal(VorratModal("add"))

  @discord.ui.button(label="Entnehmen", style=discord.ButtonStyle.red, emoji="📤", custom_id="nadehi_vorrat_rem")
  async def rem_item(self, interaction: discord.Interaction, button: discord.ui.Button):
    await interaction.response.send_modal(VorratModal("rem"))

  @discord.ui.button(label="Bestand ansehen", style=discord.ButtonStyle.secondary, emoji="🏹", custom_id="nadehi_vorrat_show")
  async def show_item(self, interaction: discord.Interaction, button: discord.ui.Button):
    await interaction.response.send_message(embed=get_vorrat_embed(), ephemeral=True)


# ==========================================
# MODALS & VIEWS: REISEN / ABMELDUNGEN
# ==========================================
class ReiseModal(discord.ui.Modal, title="Auf weite Reise / Jagd"):
  zeitraum = discord.ui.TextInput(label="Zeitraum", placeholder="z. B. 30.12. - 04.01.")
  grund = discord.ui.TextInput(label="Grund", placeholder="z. B. Große Jagd / Familie besuchen")

  async def on_submit(self, interaction: discord.Interaction):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "REPLACE INTO reisen (user_id, username, zeitraum, grund) VALUES (?, ?, ?, ?)",
        (str(interaction.user.id), interaction.user.display_name, self.zeitraum.value, self.grund.value),
    )
    conn.commit()
    conn.close()

    await sync_live_message(interaction.client, "reisen", get_reisen_embed())
    await interaction.response.send_message("✅ Du wurdest als **auf Reise** eingetragen.", ephemeral=True)


class ReisePanelView(discord.ui.View):
  def __init__(self):
    super().__init__(timeout=None)

  @discord.ui.button(label="Auf Reise gehen", style=discord.ButtonStyle.green, emoji="🐎", custom_id="nadehi_reise_add")
  async def go(self, interaction: discord.Interaction, button: discord.ui.Button):
    await interaction.response.send_modal(ReiseModal())

  @discord.ui.button(label="Zurück im Lager", style=discord.ButtonStyle.red, emoji="⛺", custom_id="nadehi_reise_del")
  async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM reisen WHERE user_id = ?", (str(interaction.user.id),))
    deleted = c.rowcount
    conn.commit()
    conn.close()

    await sync_live_message(interaction.client, "reisen", get_reisen_embed())
    msg = "⛺ Willkommen zurück im Lager!" if deleted else "Du warst nicht als abwesend eingetragen."
    await interaction.response.send_message(msg, ephemeral=True)


# ==========================================
# MODALS & VIEWS: STAMMESAKTEN
# ==========================================
class StammesakteModal(discord.ui.Modal):
  def __init__(self, target: discord.Member, stammesname="", rolle="", taten="", notizen=""):
    super().__init__(title=f"Akte: {target.display_name[:20]}")
    self.target = target
    self.sname = discord.ui.TextInput(label="Stammesname", default=stammesname, required=False)
    self.srolle = discord.ui.TextInput(label="Rolle im Stamm", placeholder="z. B. Jäger, Krieger, Heiler", default=rolle, required=False)
    self.staten = discord.ui.TextInput(label="Taten & Ehrungen", style=discord.TextStyle.paragraph, default=taten, required=False)
    self.snotizen = discord.ui.TextInput(label="Notizen", style=discord.TextStyle.paragraph, default=notizen, required=False)
    self.add_item(self.sname)
    self.add_item(self.srolle)
    self.add_item(self.staten)
    self.add_item(self.snotizen)

  async def on_submit(self, interaction: discord.Interaction):
    uid = str(self.target.id)
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT message_id FROM stammesakten WHERE user_id = ?", (uid,))
    row = c.fetchone()
    msg_id = row[0] if row else None
    new_msg_id = msg_id

    embed = build_stammesakte_embed(
        self.target, self.sname.value, self.srolle.value, self.staten.value, self.snotizen.value, interaction.user.display_name
    )

    archiv = interaction.guild.get_channel(AKTEN_ARCHIV_KANAL_ID)
    if archiv:
      if msg_id:
        try:
          old_msg = await archiv.fetch_message(msg_id)
          await old_msg.edit(embed=embed)
        except Exception:
          sent = await archiv.send(embed=embed)
          new_msg_id = sent.id
      else:
        sent = await archiv.send(embed=embed)
        new_msg_id = sent.id

    c.execute(
        """
        REPLACE INTO stammesakten (user_id, username, stammesname, rolle, taten, notizen, message_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (uid, self.target.display_name, self.sname.value, self.srolle.value, self.staten.value, self.snotizen.value, new_msg_id),
    )
    conn.commit()
    conn.close()

    await interaction.response.send_message(f"✅ Stammesakte für **{self.target.display_name}** gespeichert & aktualisiert!", ephemeral=True)


class AkteSelectView(discord.ui.View):
  def __init__(self, mode="edit"):
    super().__init__(timeout=60)
    self.mode = mode

  @discord.ui.select(cls=discord.ui.UserSelect, placeholder="Wähle ein Stammesmitglied...")
  async def pick(self, interaction: discord.Interaction, select: discord.ui.UserSelect):
    member = select.values[0]
    if not isinstance(member, discord.Member):
      member = await interaction.guild.fetch_member(member.id)

    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT stammesname, rolle, taten, notizen FROM stammesakten WHERE user_id = ?", (str(member.id),))
    row = c.fetchone()
    conn.close()

    if self.mode == "edit":
      await interaction.response.send_modal(StammesakteModal(member, *(row if row else ("", "", "", ""))))
    else:
      if not row:
        await interaction.response.send_message("❌ Für dieses Mitglied gibt es noch keine Akte.", ephemeral=True)
      else:
        await interaction.response.send_message(embed=build_stammesakte_embed(member, *row, "Archiv"), ephemeral=True)


class AktenPanelView(discord.ui.View):
  def __init__(self):
    super().__init__(timeout=None)

  @discord.ui.button(label="Akte erstellen / bearbeiten", style=discord.ButtonStyle.primary, emoji="🪶", custom_id="nadehi_akte_edit")
  async def edit(self, interaction: discord.Interaction, button: discord.ui.Button):
    await interaction.response.send_message("Wähle das Mitglied:", view=AkteSelectView("edit"), ephemeral=True)

  @discord.ui.button(label="Akte abrufen", style=discord.ButtonStyle.secondary, emoji="🔍", custom_id="nadehi_akte_view")
  async def view(self, interaction: discord.Interaction, button: discord.ui.Button):
    await interaction.response.send_message("Wähle das Mitglied:", view=AkteSelectView("view"), ephemeral=True)


# ==========================================
# MODALS & VIEWS: TICKETS (HANDEL / DIPLOMATIE)
# ==========================================
class TicketModal(discord.ui.Modal, title="Botschaft an den Stammesrat"):
  thema = discord.ui.TextInput(label="Anliegen", placeholder="z. B. Tauschhandel, Bündnis, Beschwerde")
  text = discord.ui.TextInput(label="Nachricht", style=discord.TextStyle.paragraph, placeholder="Beschreibe dein Anliegen...")

  async def on_submit(self, interaction: discord.Interaction):
    guild = interaction.guild
    user = interaction.user
    rat_role = discord.utils.get(guild.roles, name=ROLLE_STAMMESRAT)

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(read_messages=False),
        user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True),
    }
    for r in guild.roles:
      if r.permissions.administrator or (rat_role and r == rat_role):
        overwrites[r] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

    ch = await guild.create_text_channel(name=f"rat-{user.name}".lower().replace(" ", "-"), overwrites=overwrites)
    embed = discord.Embed(
        title=f"🔥 Ratsgespräch: {self.thema.value}",
        description=f"**Von:** {user.mention}\n\n{self.text.value}",
        color=discord.Color.from_rgb(178, 34, 34),
    )

    class CloseView(discord.ui.View):
      def __init__(self):
        super().__init__(timeout=None)

      @discord.ui.button(label="Gespräch schließen", style=discord.ButtonStyle.red, emoji="🔒", custom_id="nadehi_ticket_close")
      async def close(self, i_close: discord.Interaction, b: discord.ui.Button):
        await i_close.response.send_message("🔥 Das Ratsfeuer erlischt in 5 Sekunden...")
        await asyncio.sleep(5)
        await i_close.channel.delete()

    await ch.send(content=f"{user.mention} {rat_role.mention if rat_role else ''}", embed=embed, view=CloseView())

    log_ch = guild.get_channel(TICKET_LOG_KANAL_ID)
    if log_ch:
      await log_ch.send(embed=discord.Embed(
          title="📩 Neues Rats-Ticket",
          description=f"**Von:** {user.mention}\n**Kanal:** {ch.mention}\n**Thema:** {self.thema.value}",
          color=discord.Color.orange(),
      ))

    await interaction.response.send_message(f"✅ Dein privater Kanal wurde geöffnet: {ch.mention}", ephemeral=True)


class TicketPanelView(discord.ui.View):
  def __init__(self):
    super().__init__(timeout=None)

  @discord.ui.button(label="Mit dem Rat sprechen", style=discord.ButtonStyle.primary, emoji="🔥", custom_id="nadehi_ticket_open")
  async def open_t(self, interaction: discord.Interaction, button: discord.ui.Button):
    await interaction.response.send_modal(TicketModal())


# ==========================================
# VERSAMMLUNG AM LAGERFEUER
# ==========================================
class VersammlungData:
  def __init__(self, thema, zeitpunkt, rolle_mention):
    self.thema = thema
    self.zeitpunkt = zeitpunkt
    self.rolle = rolle_mention
    self.dabei = set()
    self.spaeter = set()
    self.nicht = set()

  def build_embed(self):
    embed = discord.Embed(
        title="🔥 Versammlung am Lagerfeuer",
        description=f"**Wann:** {self.zeitpunkt}\n**Thema:** {self.thema}\n**Gerufen:** {self.rolle}",
        color=discord.Color.from_rgb(205, 92, 92),
    )
    embed.add_field(name=f"Am Feuer ({len(self.dabei)})", value="\n".join(self.dabei) or "—", inline=False)
    embed.add_field(name=f"Kommt später ({len(self.spaeter)})", value="\n".join(self.spaeter) or "—", inline=False)
    embed.add_field(name=f"Nicht da ({len(self.nicht)})", value="\n".join(self.nicht) or "—", inline=False)
    return embed


class VersammlungView(discord.ui.View):
  def __init__(self, data: VersammlungData):
    super().__init__(timeout=None)
    self.data = data

  async def vote(self, interaction: discord.Interaction, status: str):
    m = interaction.user.mention
    self.data.dabei.discard(m)
    self.data.spaeter.discard(m)
    self.data.nicht.discard(m)
    getattr(self.data, status).add(m)
    await interaction.message.edit(embed=self.data.build_embed())
    await interaction.response.send_message("Deine Antwort wurde ins Feuer gelegt.", ephemeral=True)

  @discord.ui.button(label="Bin am Feuer", style=discord.ButtonStyle.green, emoji="🔥")
  async def b1(self, i: discord.Interaction, b: discord.ui.Button):
    await self.vote(i, "dabei")

  @discord.ui.button(label="Komme später", style=discord.ButtonStyle.secondary, emoji="⏳")
  async def b2(self, i: discord.Interaction, b: discord.ui.Button):
    await self.vote(i, "spaeter")

  @discord.ui.button(label="Kann nicht", style=discord.ButtonStyle.red, emoji="❌")
  async def b3(self, i: discord.Interaction, b: discord.ui.Button):
    await self.vote(i, "nicht")

# ==========================================
# AUTOMATISCHE VERSAMMLUNG (TÄGLICH 19 UHR)
# ==========================================
AKTIVE_VERSAMMLUNG = None
LETZTE_ERINNERUNG = None


def get_nadehi_role(guild: discord.Guild):
  return discord.utils.get(guild.roles, name=ROLLE_NADEHI)


async def sende_taegliche_versammlung():
  global AKTIVE_VERSAMMLUNG, LETZTE_ERINNERUNG
  kanal = bot.get_channel(LAGERFEUER_KANAL_ID)
  if not kanal:
    try:
      kanal = await bot.fetch_channel(LAGERFEUER_KANAL_ID)
    except Exception:
      return

  rolle = get_nadehi_role(kanal.guild)
  rolle_mention = rolle.mention if rolle else f"@{ROLLE_NADEHI}"

  data = VersammlungData(
      thema="Tägliches Treffen am Lagerfeuer",
      zeitpunkt="Heute, 19:00 Uhr",
      rolle_mention=rolle_mention,
  )
  AKTIVE_VERSAMMLUNG = data
  LETZTE_ERINNERUNG = datetime.now()

  await kanal.send(
      content=f"{rolle_mention} 🔥 **Tägliche Versammlung am Lagerfeuer (19:00 Uhr)!**",
      embed=data.build_embed(),
      view=VersammlungView(data),
  )


@tasks.loop(time=time(hour=19, minute=0))
async def taegliche_versammlung_loop():
  await sende_taegliche_versammlung()


@tasks.loop(hours=3)
async def erinnerung_loop():
  global LETZTE_ERINNERUNG
  if AKTIVE_VERSAMMLUNG is None:
    return

  now = datetime.now()
  if LETZTE_ERINNERUNG and (now - LETZTE_ERINNERUNG) < timedelta(hours=2, minutes=55):
    return

  kanal = bot.get_channel(LAGERFEUER_KANAL_ID)
  if not kanal:
    return

  rolle = get_nadehi_role(kanal.guild)
  rolle_mention = rolle.mention if rolle else f"@{ROLLE_NADEHI}"

  LETZTE_ERINNERUNG = now
  await kanal.send(
      f"🔔 {rolle_mention} Erinnerung: Heute um **19:00 Uhr** ist Versammlung am Lagerfeuer – tragt euch oben ein!"
    

# ==========================================
# BOT SETUP & EVENTS
# ==========================================
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def on_ready():
  for v in [WissenPanelView(), VorratPanelView(), ReisePanelView(), AktenPanelView(), TicketPanelView(), StoryPanelView()]:
    bot.add_view(v)
  synced = await bot.tree.sync()
  await sync_live_message(bot, "vorrat", get_vorrat_embed())
  await sync_live_message(bot, "reisen", get_reisen_embed())
  print(f"Häuptling Tomahawk ist online als {bot.user} | {len(synced)} Befehle synchronisiert.")


@bot.event
async def on_member_join(member: discord.Member):
  kanal = member.guild.get_channel(WILLKOMMEN_KANAL_ID)
  if not kanal:
    return

  embed = discord.Embed(
      title="🪶 Ein neuer Gast tritt ans Feuer",
      description=(
          f"Willkommen bei den **Nadehi**, {member.mention}!\n\n"
          "• Fragen zu Kultur, Sprache & Wörterbuch: `#apachen-fragen`\n"
          "• Hinterlege deine Charakter-Geschichte mit `/storypanel`\n"
          "• Kontakt zum Stammesrat oder Tauschhandel: `/ticketpanel`"
      ),
      color=discord.Color.from_rgb(139, 69, 19),
  )
  if member.guild.me and member.guild.me.display_avatar:
    embed.set_thumbnail(url=member.guild.me.display_avatar.url)
  embed.set_footer(text=f"Mitglied #{member.guild.member_count} • Häuptling Tomahawk")

  await kanal.send(embed=embed)


@bot.event
async def on_message(message: discord.Message):
  if message.author.bot:
    return

  if message.channel.id == FRAGE_KANAL_ID:
    antwort = build_frage_antwort(message.content)
    embed = discord.Embed(
        title="🪶 Häuptling Tomahawk antwortet",
        description=antwort,
        color=discord.Color.from_rgb(139, 69, 19),
    )
    await message.reply(embed=embed)

  await bot.process_commands(message)

  @bot.event
async def on_ready():
  for v in [WissenPanelView(), VorratPanelView(), ReisePanelView(), AktenPanelView(), TicketPanelView(), StoryPanelView()]:
    bot.add_view(v)
  synced = await bot.tree.sync()
  await sync_live_message(bot, "vorrat", get_vorrat_embed())
  await sync_live_message(bot, "reisen", get_reisen_embed())
  if not taegliche_versammlung_loop.is_running():
    taegliche_versammlung_loop.start()
  if not erinnerung_loop.is_running():
    erinnerung_loop.start()
  print(f"Häuptling Tomahawk ist online als {bot.user} | {len(synced)} Befehle synchronisiert.")


# ==========================================
# SLASH-BEFEHLE: LERNEN, WÖRTERBUCH & STORY
# ==========================================
@bot.tree.command(name="frage", description="Stelle Häuptling Tomahawk eine Frage über die Apachen/Ndé")
async def frage(interaction: discord.Interaction, deine_frage: str):
  antwort = build_frage_antwort(deine_frage)
  embed = discord.Embed(
      title=f"🪶 Frage: {deine_frage[:80]}",
      description=antwort,
      color=discord.Color.from_rgb(139, 69, 19),
  )
  await interaction.response.send_message(embed=embed)


@bot.tree.command(name="begriff_neu", description="Speichert einen neuen Begriff im Stammes-Wörterbuch")
@app_commands.checks.has_permissions(administrator=True)
async def begriff_neu(interaction: discord.Interaction, begriff: str, erklaerung: str, kategorie: str = "Sprache / Kultur"):
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "REPLACE INTO woerterbuch (begriff, kategorie, erklaerung, autor) VALUES (?, ?, ?, ?)",
      (begriff.strip(), kategorie.strip(), erklaerung.strip(), interaction.user.display_name),
  )
  conn.commit()
  conn.close()
  await interaction.response.send_message(
      f"📖 Begriff **{begriff}** wurde ins Wörterbuch aufgenommen! Häuptling Tomahawk nutzt ihn ab sofort im Fragekanal.",
      ephemeral=True,
  )


@bot.tree.command(name="begriff_loeschen", description="Löscht einen Begriff aus dem Wörterbuch")
@app_commands.checks.has_permissions(administrator=True)
async def begriff_loeschen(interaction: discord.Interaction, begriff: str):
  conn = get_conn()
  c = conn.cursor()
  c.execute("DELETE FROM woerterbuch WHERE LOWER(begriff) = LOWER(?)", (begriff.strip(),))
  deleted = c.rowcount
  conn.commit()
  conn.close()
  msg = f"🗑️ Begriff **{begriff}** wurde gelöscht." if deleted else "❌ Begriff nicht gefunden."
  await interaction.response.send_message(msg, ephemeral=True)


@bot.tree.command(name="woerterbuch", description="Zeigt alle selbst eingetragenen Begriffe im Wörterbuch")
async def woerterbuch(interaction: discord.Interaction):
  conn = get_conn()
  c = conn.cursor()
  c.execute("SELECT begriff, kategorie, erklaerung FROM woerterbuch ORDER BY begriff ASC")
  rows = c.fetchall()
  conn.close()

  embed = discord.Embed(
      title="📖 Lern- & Stammes-Wörterbuch der Nadehi",
      color=discord.Color.from_rgb(139, 69, 19),
  )
  if not rows:
    embed.description = "Das Wörterbuch ist noch leer. Füge Begriffe mit **`/begriff_neu`** hinzu!"
  else:
    lines = []
    for b, k, e in rows:
      kat = f" *({k})*" if k else ""
      lines.append(f"• **{b}**{kat}: {e}")
    embed.description = "\n".join(lines)[:4000]

  embed.set_footer(text=f"{len(rows)} Einträge • Häuptling Tomahawk")
  await interaction.response.send_message(embed=embed)


@bot.tree.command(name="storypanel", description="Postet das Charakter-Story-Panel")
@app_commands.checks.has_permissions(administrator=True)
async def storypanel(interaction: discord.Interaction):
  embed = discord.Embed(
      title="📜 Chronik & Charakter-Geschichten der Nadehi",
      description="Schreibe deine eigene Charakter-Geschichte für den Stamm oder lies die Geschichten deiner Gefährten.",
      color=discord.Color.from_rgb(150, 90, 45),
  )
  await interaction.channel.send(embed=embed, view=StoryPanelView())
  await interaction.response.send_message("Story-Panel gesendet!", ephemeral=True)


@bot.tree.command(
    name="rollen_umfrage",
    description="Startet eine Umfrage mit allen Discord-Mitgliedern zum Ankreuzen",
)
@app_commands.checks.has_permissions(administrator=True)
@app_commands.describe(
    rolle="Welche Rolle wird gewählt? (z. B. Häuptling, Schamane, Pferdetrainer)",
    max_auswahl="Wie viele Personen darf jeder ankreuzen? (1 bis 10)",
    beschreibung="Kurzer Info-Text zur Wahl (optional)",
)
async def rollen_umfrage(
    interaction: discord.Interaction,
    rolle: str,
    max_auswahl: int = 1,
    beschreibung: str = "Stimmt ab, wer diese Aufgabe bei den Nadehi übernehmen soll!",
):
  max_auswahl = max(1, min(10, max_auswahl))
  data = RollenUmfrageData(
      titel=f"Wer soll {rolle} sein?",
      beschreibung=beschreibung,
      max_auswahl=max_auswahl,
  )
  await interaction.channel.send(
      embed=data.build_embed(interaction.guild),
      view=RollenUmfrageView(data),
  )
  await interaction.response.send_message(f"✅ Umfrage für **{rolle}** wurde gestartet!", ephemeral=True)


# ==========================================
# SLASH-BEFEHLE: PANELS & VERWALTUNG
# ==========================================
@bot.tree.command(name="wissenpanel", description="Postet das interaktive Apachen-Wissensmenü")
@app_commands.checks.has_permissions(administrator=True)
async def wissenpanel(interaction: discord.Interaction):
  embed = discord.Embed(
      title="🪶 Wissen der Ndé / Apachen",
      description="Wähle unten ein Thema aus oder stelle deine Frage direkt hier im Fragekanal!",
      color=discord.Color.from_rgb(139, 69, 19),
  )
  await interaction.channel.send(embed=embed, view=WissenPanelView())
  await interaction.response.send_message("Wissenspanel gesendet!", ephemeral=True)


@bot.tree.command(name="vorratpanel", description="Postet das Vorratslager-Panel")
@app_commands.checks.has_permissions(administrator=True)
async def vorratpanel(interaction: discord.Interaction):
  await interaction.channel.send(
      embed=discord.Embed(title="🏹 Stammesvorrat verwalten", description="Nutze die Buttons zum Einlagern oder Entnehmen.", color=discord.Color.from_rgb(139, 69, 19)),
      view=VorratPanelView(),
  )
  await interaction.response.send_message("Vorratspanel gesendet!", ephemeral=True)


@bot.tree.command(name="vorratliste", description="Postet die dauerhaft verknüpfte Live-Vorratsliste")
@app_commands.checks.has_permissions(administrator=True)
async def vorratliste(interaction: discord.Interaction):
  msg = await interaction.channel.send(embed=get_vorrat_embed())
  save_live_message("vorrat", interaction.channel.id, msg.id)
  await interaction.response.send_message("Live-Vorratsliste verknüpft!", ephemeral=True)


@bot.tree.command(name="reisepanel", description="Postet das Abmelde-/Reisepanel")
@app_commands.checks.has_permissions(administrator=True)
async def reisepanel(interaction: discord.Interaction):
  await interaction.channel.send(
      embed=discord.Embed(title="🐎 Abmeldung / Große Reise", description="Melde dich hier ab, wenn du länger nicht im Lager bist.", color=discord.Color.from_rgb(160, 82, 45)),
      view=ReisePanelView(),
  )
  await interaction.response.send_message("Reisepanel gesendet!", ephemeral=True)


@bot.tree.command(name="reiseliste", description="Postet die dauerhaft verknüpfte Live-Reiseliste")
@app_commands.checks.has_permissions(administrator=True)
async def reiseliste(interaction: discord.Interaction):
  msg = await interaction.channel.send(embed=get_reisen_embed())
  save_live_message("reisen", interaction.channel.id, msg.id)
  await interaction.response.send_message("Live-Reiseliste verknüpft!", ephemeral=True)


@bot.tree.command(name="stammakten", description="Postet das Stammesakten-Panel")
@app_commands.checks.has_permissions(administrator=True)
async def stammakten(interaction: discord.Interaction):
  await interaction.channel.send(
      embed=discord.Embed(title="🪶 Akten der Nadehi", description="Erstelle, bearbeite oder lese Stammesakten.", color=discord.Color.from_rgb(120, 60, 30)),
      view=AktenPanelView(),
  )
  await interaction.response.send_message("Aktenpanel gesendet!", ephemeral=True)


@bot.tree.command(name="ticketpanel", description="Postet das Ticket-Panel für Handel & Diplomatie")
@app_commands.checks.has_permissions(administrator=True)
async def ticketpanel(interaction: discord.Interaction):
  await interaction.channel.send(
      embed=discord.Embed(title="🔥 Stammesrat & Tauschhandel", description="Öffne ein privates Gespräch mit dem Stammesrat.", color=discord.Color.from_rgb(178, 34, 34)),
      view=TicketPanelView(),
  )
  await interaction.response.send_message("Ticketpanel gesendet!", ephemeral=True)


@bot.tree.command(name="versammlung", description="Ruft den Stamm ans Lagerfeuer")
@app_commands.checks.has_permissions(administrator=True)
async def versammlung(interaction: discord.Interaction, thema: str, zeitpunkt: str, rolle: discord.Role):
  data = VersammlungData(thema, zeitpunkt, rolle.mention)
  ch = interaction.guild.get_channel(LAGERFEUER_KANAL_ID) or interaction.channel
  await ch.send(content=f"{rolle.mention} 🔥 **Versammlung am Lagerfeuer!**", embed=data.build_embed(), view=VersammlungView(data))
  await interaction.response.send_message("Versammlung wurde ausgerufen!", ephemeral=True)


@bot.tree.command(name="willkommentest", description="Testet die Willkommensnachricht mit deinem Profil")
@app_commands.checks.has_permissions(administrator=True)
async def willkommentest(interaction: discord.Interaction):
  await on_member_join(interaction.user)
  await interaction.response.send_message("Willkommensnachricht ausgelöst!", ephemeral=True)


# ==========================================
# KEEP-ALIVE WEBSERVER FÜR RENDER
# ==========================================
class KeepAliveHandler(BaseHTTPRequestHandler):
  def do_GET(self):
    self.send_response(200)
    self.send_header("Content-type", "text/plain")
    self.end_headers()
    self.wfile.write(b"Haeuptling Tomahawk ist online!")

  def do_HEAD(self):
    self.send_response(200)
    self.send_header("Content-type", "text/plain")
    self.end_headers()

  def log_message(self, format, *args):
    return


def run_web():
  port = int(os.getenv("PORT", 10000))
  HTTPServer(("0.0.0.0", port), KeepAliveHandler).serve_forever()


threading.Thread(target=run_web, daemon=True).start()

# ==========================================
# BOT STARTEN
# ==========================================
TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
  raise RuntimeError("DISCORD_TOKEN ist nicht gesetzt!")
bot.run(TOKEN)
