import asyncio
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
import sqlite3
import threading
import discord
from discord import app_commands
from discord.ext import commands

# ==========================================
# EINSTELLUNGEN FÜR DIE NADEHI
# ==========================================
LAGERFEUER_KANAL_ID = 1587226172389982249  # Kanal für Versammlungen / Appelle
FRAGE_KANAL_ID = 1587226598187475126  # Kanal für Fragen über Apachen / Ndé
AKTEN_ARCHIV_KANAL_ID = 1587226806090731561  # Kanal für Stammesakten
TICKET_LOG_KANAL_ID = 1587239871989284874  # Kanal für Ticket-Meldungen
WILLKOMMEN_KANAL_ID = 1586849225398947901  # Kanal für Willkommensnachrichten

ROLLE_NADEHI = "Nadehi"
ROLLE_STAMMESRAT = "Stammesrat"


# ==========================================
# DATENBANK (SQLite)
# ==========================================
def init_db():
  conn = sqlite3.connect("nadehi.db")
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
  conn.commit()
  conn.close()


init_db()


# ==========================================
# WISSENSDATENBANK: APACHEN / NDÉ / NADEHI
# ==========================================
APACHEN_WISSEN = {
    "name": (
        "**Was bedeutet Ndé / Apache?**\n"
        "Die Apachen nennen sich selbst **Ndé** (oder *Ndee* / *Indé*), was so viel wie „das Volk“ oder „die Menschen“ bedeutet. "
        "Der Name *Apache* stammt ursprünglich von Nachbarvölkern und spanischen Siedlern. Die **Nadehi** orientieren sich in unserem RP an der Kultur, Ehre und Naturverbundenheit der Ndé."
    ),
    "natur": (
        "**Verbundenheit mit der Natur & Überleben**\n"
        "Die Ndé kannten ihre Heimat (Berge, Wüsten, Flüsse und Wälder) bis ins kleinste Detail. Sie benannten markante Felsen, Bäume, Höhlen und Quellen, um sich jederzeit zurechtzufinden. "
        "Auch nachts orientierten sie sich an den Sternen, und Kinder lernten früh, welche Pflanzen essbar oder heilend sind (z. B. Agave und Eicheln)."
    ),
    "alltag": (
        "**Alltag, Jagen & Rollen im Stamm**\n"
        "Die Ndé waren nicht nur Jäger und Krieger, sondern Meister des Rückzugs, der Tarnung und der Selbstversorgung. "
        "Männer wie Frauen trugen zum Überleben der Gemeinschaft bei: Ob bei der Jagd, dem Sammeln von Nahrung oder dem Handwerk. "
        "Die Frauen flochten unter anderem kunstvolle Körbe aus Weide, Pappel und Sumach (sogenannte *burden baskets*), die mit Lederfransen und Pflanzenfasern verziert wurden."
    ),
    "wohnen": (
        "**Wie wohnten die Apachen? (Wickiup)**\n"
        "Traditionell lebten viele Apachen in **Wickiups** (auch *Gowa* genannt) – kuppelförmigen Hütten aus gebogenen Ästen, bedeckt mit Zweigen, Gras, Schilf oder Fellen. "
        "Sie waren leicht auf- und abzubauen und schützten gut vor Hitze und Kälte."
    ),
    "taenze": (
        "**Zeremonien, Musik & Geisterwelt**\n"
        "Musik und Gesänge wurden mündlich von Generation zu Generation weitergegeben, besonders abends am Feuer. "
        "Bekannt sind traditionelle Tänze der Berggeister (*Gaan*-Tänzer): Vier schwarz maskierte Tänzer stehen für die vier Himmelsrichtungen, begleitet von einem fünften Tänzer, der böse Geister fernhält. "
        "Typische Instrumente sind Flöten, Trommeln und die einsaitige Apache-Violine aus Agavenholz."
    ),
    "geschichte": (
        "**Geschichte & Zusammenleben**\n"
        "Die Ndé lebten meist in kleineren, sehr mobilen Gruppen und Familienverbänden, die sich bei Bedarf zu größeren Räten versammelten. "
        "Konflikte oder Überfälle wurden strategisch und vorsichtig geführt – Frieden, Schutz der Familie und Respekt vor dem Land standen im Vordergrund. "
        "Berühmte Persönlichkeiten der Apachen-Geschichte sind unter anderem **Geronimo**, **Cochise** und **Mangas Coloradas**."
    ),
    "rp": (
        "**Tipps für authentisches Nadehi-RP in RedM**\n"
        "• **Respekt vor dem Land:** Verschwende nichts von erlegten Tieren.\n"
        "• **Ruhiges Auftreten:** Beobachte erst, bevor du sprichst oder handelst.\n"
        "• **Gemeinschaft:** Entscheidungen trifft der Stamm gemeinsam am Feuer im Rat.\n"
        "• **Sprache & Stil:** Nutze bildhafte, ruhige Sprache ohne modernes Slang-Vokabular."
    ),
}

KEYWORDS = {
    "name": ["ndé", "nde", "nadehi", "bedeutung", "name", "heißt", "apache"],
    "natur": ["natur", "land", "pflanze", "stern", "überleben", "wald", "wüste", "berg", "agave", "orientierung"],
    "alltag": ["alltag", "jagen", "jagd", "frau", "mann", "rolle", "korb", "körbe", "leben", "lebten", "essen", "nahrung"],
    "wohnen": ["wohn", "haus", "hütte", "zelt", "wickiup", "gowa", "tipi", "schlaf"],
    "taenze": ["tanz", "tänz", "musik", "lied", "gesang", "geist", "zeremonie", "violine", "trommel", "flöte", "gaan", "fest"],
    "geschichte": ["geschichte", "früher", "geronimo", "cochise", "krieg", "kampf", "frieden", "historisch", "stamm"],
    "rp": ["rp", "redm", "tipp", "spielen", "verhalten", "regel", "sprache"],
}


def find_apache_answer(text: str) -> str:
  text_low = text.lower()
  best_key = None
  best_score = 0

  for key, words in KEYWORDS.items():
    score = sum(1 for w in words if w in text_low)
    if score > best_score:
      best_score = score
      best_key = key

  if best_key:
    return APACHEN_WISSEN[best_key]

  return (
      "Howgh! Zu dieser Frage habe ich im Geist der Ahnen noch keinen genauen Eintrag.\n"
      "Du kannst mich unter anderem fragen zu:\n"
      "• **Name & Bedeutung** (`Was bedeutet Ndé?`)\n"
      "• **Wohnen** (`Wie wohnten Apachen? / Wickiup`)\n"
      "• **Alltag & Jagd** (`Rollen von Mann und Frau, Körbe`)\n"
      "• **Natur & Überleben** (`Pflanzen, Sterne, Orientierung`)\n"
      "• **Musik, Tänze & Zeremonien** (`Gaan-Tänzer, Flöte`)\n"
      "• **Geschichte & RP-Tipps**"
  )


# ==========================================
# EMBED HELFER
# ==========================================
def get_vorrat_embed():
  conn = sqlite3.connect("nadehi.db")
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
    text = ""
    for name, menge, min_menge in rows:
      warn = " ⚠️ *(wenig Vorrat!)*" if menge < min_menge else ""
      text += f"• **{name}:** {menge} Stk.{warn}\n"
    embed.description += text

  embed.set_footer(text=f"Häuptling Tomahawk • Stand: {datetime.now().strftime('%d.%m.%Y %H:%M')}")
  return embed


def get_reisen_embed():
  conn = sqlite3.connect("nadehi.db")
  c = conn.cursor()
  c.execute("SELECT username, zeitraum, grund FROM reisen")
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


live_vorrat_msg = None
live_reisen_msg = None


# ==========================================
# MODALS & VIEWS: WISSENSPANEL
# ==========================================
class WissenSelect(discord.ui.Select):
  def __init__(self):
    options = [
        discord.SelectOption(label="Name & Bedeutung (Ndé)", value="name", emoji="🪶"),
        discord.SelectOption(label="Natur & Überleben", value="natur", emoji="🌲"),
        discord.SelectOption(label="Alltag, Jagd & Rollen", value="alltag", emoji="🏹"),
        discord.SelectOption(label="Wohnen (Wickiup)", value="wohnen", emoji="⛺"),
        discord.SelectOption(label="Tänze, Musik & Geister", value="taenze", emoji="🔥"),
        discord.SelectOption(label="Geschichte der Apachen", value="geschichte", emoji="📜"),
        discord.SelectOption(label="Tipps für Nadehi-RP", value="rp", emoji="🐎"),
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
    self.name_in = discord.ui.TextInput(label="Gegenstand", placeholder="z. B. Pfeile, Hirschfleisch, Heilkräuter")
    self.menge_in = discord.ui.TextInput(label="Menge", placeholder="z. B. 10")
    self.add_item(self.name_in)
    self.add_item(self.menge_in)

  async def on_submit(self, interaction: discord.Interaction):
    try:
      qty = int(self.menge_in.value.strip())
      if qty <= 0:
        raise ValueError
    except ValueError:
      await interaction.response.send_message("❌ Bitte gib eine gültige positive Zahl ein.", ephemeral=True)
      return

    item = self.name_in.value.strip()
    conn = sqlite3.connect("nadehi.db")
    c = conn.cursor()
    c.execute("SELECT menge FROM vorrat WHERE name = ?", (item,))
    row = c.fetchone()

    if self.mode == "add":
      if row:
        c.execute("UPDATE vorrat SET menge = ? WHERE name = ?", (row[0] + qty, item))
      else:
        c.execute("INSERT INTO vorrat (name, menge, min_menge) VALUES (?, ?, ?)", (item, qty, 5))
      msg = f"✅ **{qty}x {item}** wurden ins Stammeslager gelegt."
    else:
      if not row or row[0] < qty:
        conn.close()
        await interaction.response.send_message("❌ Nicht genug Vorrat vorhanden!", ephemeral=True)
        return
      c.execute("UPDATE vorrat SET menge = ? WHERE name = ?", (row[0] - qty, item))
      msg = f"🏹 **{qty}x {item}** wurden aus dem Lager entnommen."

    conn.commit()
    conn.close()

    if live_vorrat_msg:
      try:
        await live_vorrat_msg.edit(embed=get_vorrat_embed())
      except Exception:
        pass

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
  zeitraum = discord.ui.TextInput(label="Zeitraum", placeholder="z. B. 29.12. - 03.01.")
  grund = discord.ui.TextInput(label="Grund", placeholder="z. B. Große Jagd / Familie besuchen")

  async def on_submit(self, interaction: discord.Interaction):
    conn = sqlite3.connect("nadehi.db")
    c = conn.cursor()
    c.execute(
        "REPLACE INTO reisen (user_id, username, zeitraum, grund) VALUES (?, ?, ?, ?)",
        (str(interaction.user.id), interaction.user.display_name, self.zeitraum.value, self.grund.value),
    )
    conn.commit()
    conn.close()

    if live_reisen_msg:
      try:
        await live_reisen_msg.edit(embed=get_reisen_embed())
      except Exception:
        pass

    await interaction.response.send_message("✅ Du wurdest als **auf Reise** eingetragen.", ephemeral=True)


class ReisePanelView(discord.ui.View):
  def __init__(self):
    super().__init__(timeout=None)

  @discord.ui.button(label="Auf Reise gehen", style=discord.ButtonStyle.green, emoji="🐎", custom_id="nadehi_reise_add")
  async def go(self, interaction: discord.Interaction, button: discord.ui.Button):
    await interaction.response.send_modal(ReiseModal())

  @discord.ui.button(label="Zurück im Lager", style=discord.ButtonStyle.red, emoji="⛺", custom_id="nadehi_reise_del")
  async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
    conn = sqlite3.connect("nadehi.db")
    c = conn.cursor()
    c.execute("DELETE FROM reisen WHERE user_id = ?", (str(interaction.user.id),))
    deleted = c.rowcount
    conn.commit()
    conn.close()

    if live_reisen_msg:
      try:
        await live_reisen_msg.edit(embed=get_reisen_embed())
      except Exception:
        pass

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
    conn = sqlite3.connect("nadehi.db")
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

    conn = sqlite3.connect("nadehi.db")
    c = conn.cursor()
    c.execute("SELECT stammesname, rolle, taten, notizen FROM stammesakten WHERE user_id = ?", (str(member.id),))
    row = c.fetchone()
    conn.close()

    if self.mode == "edit":
      await interaction.response.send_modal(
          StammesakteModal(member, *(row if row else ("", "", "", "")))
      )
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
# BOT SETUP & EVENTS
# ==========================================
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def on_ready():
  for v in [WissenPanelView(), VorratPanelView(), ReisePanelView(), AktenPanelView(), TicketPanelView()]:
    bot.add_view(v)
  synced = await bot.tree.sync()
  print(f"Häuptling Tomahawk ist online als {bot.user} | {len(synced)} Befehle synchronisiert.")


@bot.event
async def on_message(message: discord.Message):
  if message.author.bot:
    return

  # Automatische Antwort im Apachen-Fragekanal
  if message.channel.id == FRAGE_KANAL_ID:
    antwort = find_apache_answer(message.content)
    embed = discord.Embed(
        title="🪶 Häuptling Tomahawk antwortet",
        description=antwort,
        color=discord.Color.from_rgb(139, 69, 19),
    )
    await message.reply(embed=embed)

  await bot.process_commands(message)


# ==========================================
# SLASH-BEFEHLE
# ==========================================
@bot.tree.command(name="frage", description="Stelle Häuptling Tomahawk eine Frage über die Apachen/Ndé")
async def frage(interaction: discord.Interaction, deine_frage: str):
  antwort = find_apache_answer(deine_frage)
  embed = discord.Embed(
      title=f"🪶 Frage: {deine_frage[:80]}",
      description=antwort,
      color=discord.Color.from_rgb(139, 69, 19),
  )
  await interaction.response.send_message(embed=embed)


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


@bot.tree.command(name="vorratliste", description="Postet die Live-Vorratsliste")
@app_commands.checks.has_permissions(administrator=True)
async def vorratliste(interaction: discord.Interaction):
  global live_vorrat_msg
  live_vorrat_msg = await interaction.channel.send(embed=get_vorrat_embed())
  await interaction.response.send_message("Live-Vorratsliste eingerichtet!", ephemeral=True)


@bot.tree.command(name="reisepanel", description="Postet das Abmelde-/Reisepanel")
@app_commands.checks.has_permissions(administrator=True)
async def reisepanel(interaction: discord.Interaction):
  await interaction.channel.send(
      embed=discord.Embed(title="🐎 Abmeldung / Große Reise", description="Melde dich hier ab, wenn du länger nicht im Lager bist.", color=discord.Color.from_rgb(160, 82, 45)),
      view=ReisePanelView(),
  )
  await interaction.response.send_message("Reisepanel gesendet!", ephemeral=True)


@bot.tree.command(name="reiseliste", description="Postet die Live-Liste der Abwesenden")
@app_commands.checks.has_permissions(administrator=True)
async def reiseliste(interaction: discord.Interaction):
  global live_reisen_msg
  live_reisen_msg = await interaction.channel.send(embed=get_reisen_embed())
  await interaction.response.send_message("Reiseliste eingerichtet!", ephemeral=True)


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


# ==========================================
# KEEP-ALIVE WEBSERVER FÜR RENDER
# ==========================================
class KeepAliveHandler(BaseHTTPRequestHandler):
  def do_GET(self):
    self.send_response(200)
    self.send_header("Content-type", "text/plain")
    self.end_headers()
    self.wfile.write(b"Haeuptling Tomahawk ist online!")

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
bot.run(TOKEN)
