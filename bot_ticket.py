import asyncio
import io
import json
import os
from contextlib import closing
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

try:
    import psycopg2
except ImportError:
    psycopg2 = None

TZ = ZoneInfo("Europe/Paris")

# ==================== CONFIG ====================
STAFF_ROLE_NAME = "tickets"   # rôle qui voit les tickets des dossiers non réglés avec /ticketacces

# Catégorie Discord où sont créés les tickets de chaque type
CATEGORIES = {
    "recrutement": 1564652583778517123,
    "groupe_independant": 1564653168913023109,
    "affilie": 1564653286479634473,
    "autre": 1564653481825017876,
}

# type -> (nom affiché, emoji, début du nom du salon, couleur, peut être activé/désactivé)
TYPES = {
    "recrutement": ("Recrutement", "👤", "recrutement", 0x00ff00, True),
    "affilie": ("Affilié", "🤝", "affilie", 0xffaa00, True),
    "groupe_independant": ("Groupe indépendant", "🏴", "groupe-independant", 0x9b59b6, False),
    "autre": ("Autre demande", "❓", "autre-demande", 0x7289da, False),
}

QUESTIONNAIRES = {
    "recrutement": ("📋 Questionnaire Recrutement", (
        "Bonjour,\n"
        "Pour un meilleur traitement de ta demande :\n\n"
        "1) Si ta demande correspond à un point ci-dessous, suis la démarche.\n"
        "2) Sinon, écris ta demande manuellement en donnant un maximum de détails.\n\n"
        "– Recrutement\n\n"
        "♕ 𝐃𝐞𝐬𝐜𝐫𝐢𝐩𝐭𝐢𝐨𝐧 𝐇𝐑𝐏 ♕\n"
        "♕︎ 𝐀𝐠𝐞 :\n"
        "♕︎ 𝐇𝐞𝐮𝐫𝐞 𝐑𝐏 (screen) :\n"
        "♕︎ 𝐏𝐨𝐬𝐬𝐢𝐛𝐢𝐥𝐢𝐭𝐞́ 𝐝𝐞 𝐆𝐎𝐏𝐫𝐨 :\n"
        "♕︎ 𝐕𝐨𝐮𝐬 𝐞̂𝐭𝐞𝐬-𝐯𝐨𝐮𝐬 𝐝𝐞́𝐣𝐚̀ 𝐟𝐚𝐢𝐭 𝐛𝐚𝐧 ?\n"
        "♕︎ 𝐃𝐢𝐬𝐩𝐨𝐧𝐢𝐛𝐢𝐥𝐢𝐭𝐞́ :\n\n"
        "♕ 𝐀𝐬𝐩𝐞𝐜𝐭 𝐜𝐫𝐢𝐦𝐢𝐧𝐞𝐥 ♕\n"
        "♕︎ 𝐓𝐞𝐬 𝐦𝐨𝐭𝐢𝐯𝐚𝐭𝐢𝐨𝐧𝐬 𝐚̀ 𝐧𝐨𝐮𝐬 𝐫𝐞𝐣𝐨𝐢𝐧𝐝𝐫𝐞 :\n"
        "♕︎ 𝐏𝐚𝐬𝐬ée 𝐎𝐫𝐠𝐚𝐧𝐢𝐬𝐚𝐭𝐢𝐨𝐧𝐬 :\n"
        "♕︎ 𝐏𝐚𝐬𝐬ée 𝐆𝐚𝐧𝐠 :\n"
        "♕︎ 𝐏𝐏𝐀 (𝐩𝐞𝐫𝐦𝐢𝐬 𝐚𝐫𝐦𝐞) :\n"
        "♕︎ 𝐀𝐫𝐦𝐞𝐬 :\n"
        "♕︎ 𝐕𝐞́𝐡𝐢𝐜𝐮𝐥𝐞 𝐩𝐞𝐫𝐬𝐨𝐧𝐧𝐞𝐥 :\n"
        "♕︎ 𝐂𝐨𝐧𝐧𝐚𝐢𝐬𝐬𝐚𝐧𝐜𝐞 𝐝𝐮 𝐫𝐞̀𝐠𝐥𝐞𝐦𝐞𝐧𝐭𝐬 :\n"
        "♕︎ 𝐂𝐨𝐧𝐧𝐚𝐢𝐬𝐬𝐚𝐧𝐜𝐞 𝐝𝐞 𝐥'𝐢𝐥𝐥𝐞́𝐠𝐚𝐥 :\n\n"
        "♕ 𝐏𝐞𝐫𝐬𝐨𝐧𝐧𝐚𝐥𝐢𝐭𝐞́ ♕\n"
        "♕︎ 𝐐𝐮𝐚𝐥𝐢𝐭𝐞́𝐬 :\n"
        "♕︎ 𝐃𝐞́𝐟𝐚𝐮𝐭𝐬 :"
    )),
    "groupe_independant": ("🏴 Questionnaire Groupe Indépendant", (
        "Merci de répondre aux questions suivantes :\n\n"
        "1. **Présentation du groupe** :\n"
        "2. **Nom du groupe** :\n"
        "3. **Type de groupe** :\n"
        "4. **Activité illégale** :\n"
        "5. **Avez-vous pour objectif de passer reconnu ?** :\n"
        "6. **Êtes-vous affilié ? Si oui, quels groupes ?** :\n"
        "7. **Numéro des leads** :\n"
        "8. **Lieu du QG** :"
    )),
}


# ==================== SAUVEGARDE DE LA CONFIG ====================
# Sur Railway, les fichiers sont effacés à chaque redéploiement : si DATABASE_URL existe,
# la config (salon de logs, recrutement ouvert/fermé) est gardée dans PostgreSQL.
DATABASE_URL = os.getenv("DATABASE_URL")
USE_DB = bool(DATABASE_URL and psycopg2)
CONFIG_FILE = Path("ticket_config.json")
DEFAULT_CONFIG = {"recrutement": True, "affilie": True, "log_channel_id": None}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        if USE_DB:
            with closing(psycopg2.connect(DATABASE_URL, connect_timeout=5)) as conn, conn.cursor() as c:
                c.execute("CREATE TABLE IF NOT EXISTS ticket_config (key TEXT PRIMARY KEY, value TEXT)")
                conn.commit()
                c.execute("SELECT key, value FROM ticket_config")
                cfg.update({k: json.loads(v) for k, v in c.fetchall()})
        elif CONFIG_FILE.exists():
            cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    except Exception as e:
        print(f"⚠️ Config illisible, valeurs par défaut utilisées : {e!r}")
    return cfg


def save_config():
    try:
        if USE_DB:
            with closing(psycopg2.connect(DATABASE_URL, connect_timeout=5)) as conn, conn.cursor() as c:
                for k, v in config.items():
                    c.execute("""INSERT INTO ticket_config (key, value) VALUES (%s, %s)
                                 ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value""", (k, json.dumps(v)))
                conn.commit()
        else:
            CONFIG_FILE.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        print(f"⚠️ Impossible de sauvegarder la config : {e!r}")


config = load_config()


# ==================== BOT ====================
class TicketBot(commands.Bot):
    async def setup_hook(self):
        # Boutons permanents (marchent après un redémarrage) + envoi des commandes / à Discord
        self.add_view(TicketPanelView())
        self.add_view(TicketStaffView())
        self.add_view(CloseTicketView())
        try:
            await self.tree.sync()
            print("✅ Commandes slash synchronisées.")
        except Exception as e:
            print(f"Erreur sync : {e!r}")


intents = discord.Intents.default()
intents.message_content = True   # nécessaire pour lire les messages dans le transcript
intents.members = True
# Pas de préfixe "!" : il est déjà utilisé par le bot quota (sinon erreurs en boucle dans les logs)
bot = TicketBot(command_prefix=commands.when_mentioned, intents=intents)


# ==================== OUTILS ====================
def marqueur(user_id):
    """Texte caché dans le sujet du salon pour savoir à qui appartient le ticket."""
    return f"owner:{user_id}"


def proprietaire(channel):
    """ID du membre qui a ouvert le ticket (lu dans le sujet du salon), ou None."""
    topic = getattr(channel, "topic", None) or ""
    for part in topic.split():
        if part.startswith("owner:") and part[6:].isdigit():
            return int(part[6:])
    return None


def ticket_ouvert(guild, user_id):
    m = marqueur(user_id)
    return next((ch for ch in guild.text_channels if ch.topic and m in ch.topic), None)


ACCES_STAFF = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True,
                                          attach_files=True, embed_links=True)


def roles_acces(guild, key):
    """Rôles qui voient les tickets de ce type : ceux de /ticketacces, sinon le rôle STAFF_ROLE_NAME."""
    ids = config.get(f"acces_{key}")
    if ids is None:
        role = discord.utils.get(guild.roles, name=STAFF_ROLE_NAME)
        return [role] if role else []
    return [r for r in (guild.get_role(i) for i in ids) if r]


def tickets_du_dossier(guild, key):
    """Tickets actuellement ouverts de ce type (les autres salons de la catégorie ne sont pas touchés)."""
    debut = TYPES[key][2] + "-"
    return [ch for ch in guild.text_channels
            if ch.category_id == CATEGORIES.get(key) and (proprietaire(ch) or ch.name.startswith(debut))]


def panel_embed():
    def etat(key):
        return "🟢 Ouvert" if config[key] else "🔴 Fermé"
    return discord.Embed(
        title="Centre d'assistance",
        description=("Choisis une catégorie dans la liste ci-dessous pour ouvrir un ticket.\n"
                     "Merci de donner le plus d'informations possible.\n\n"
                     f"**👤 Recrutement : {etat('recrutement')}**\n"
                     f"**🤝 Affilié : {etat('affilie')}**"),
        color=0x2b2d31,
    )


async def generate_transcript(channel, closer):
    lignes = []
    async for m in channel.history(limit=None, oldest_first=True):
        when = m.created_at.astimezone(TZ).strftime("%d/%m/%Y %H:%M")
        contenu = m.content or ""
        for e in m.embeds:
            contenu += f" [Embed : {e.title or 'sans titre'}]"
        for a in m.attachments:
            contenu += f" [Fichier : {a.filename} - {a.url}]"
        lignes.append(f"[{when}] {m.author.display_name} ({m.author}) : {contenu.strip() or '[vide]'}")

    owner = proprietaire(channel)
    entete = (f"=== TRANSCRIPT TICKET ===\n"
              f"Salon : #{channel.name}\n"
              f"Ouvert par : {owner or 'inconnu'}\n"
              f"Fermé par : {closer} ({closer.id})\n"
              f"Date : {datetime.now(TZ):%d/%m/%Y %H:%M} (heure de Paris)\n"
              f"Messages : {len(lignes)}\n"
              f"{'=' * 40}\n\n")
    return io.BytesIO((entete + "\n".join(lignes)).encode("utf-8")), len(lignes)


# ==================== FERMETURE DU TICKET ====================
_fermetures = set()   # salons en cours de fermeture (évite les doubles clics)


class ConfirmClose(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=60)

    @discord.ui.button(label="Oui, fermer", emoji="🔒", style=discord.ButtonStyle.danger)
    async def oui(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel = interaction.channel
        if channel.id in _fermetures:
            return await interaction.response.edit_message(content="⏳ Déjà en cours de fermeture.", view=None)
        _fermetures.add(channel.id)
        await interaction.response.edit_message(content="🔒 Fermeture en cours...", view=None)
        await channel.send(f"🔒 Ticket fermé par {interaction.user.mention}. Suppression dans 5 secondes...")

        try:
            fichier, nb = await generate_transcript(channel, interaction.user)
            log_channel = interaction.guild.get_channel(config.get("log_channel_id") or 0)
            if log_channel:
                owner = proprietaire(channel)
                embed = discord.Embed(title="📁 Ticket fermé", color=discord.Color.red(),
                                      timestamp=datetime.now(TZ))
                embed.add_field(name="Ticket", value=f"#{channel.name}")
                embed.add_field(name="Ouvert par", value=f"<@{owner}>" if owner else "inconnu")
                embed.add_field(name="Fermé par", value=interaction.user.mention)
                embed.set_footer(text=f"{nb} message(s)")
                await log_channel.send(embed=embed,
                                       file=discord.File(fp=fichier, filename=f"transcript-{channel.name}.txt"))
        except Exception as e:
            print(f"Erreur transcript : {e!r}")

        await asyncio.sleep(5)
        try:
            await channel.delete(reason=f"Ticket fermé par {interaction.user}")
        except discord.NotFound:
            pass
        except Exception as e:
            print(f"Erreur suppression ticket : {e!r}")
            await channel.send("❌ Je n'arrive pas à supprimer ce salon (permission « Gérer les salons » ?).")
        finally:
            _fermetures.discard(channel.id)

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.secondary)
    async def non(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="👍 Fermeture annulée.", view=None)


class CloseTicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Fermer le ticket", emoji="🔒", style=discord.ButtonStyle.red, custom_id="close_ticket")
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("Tu veux vraiment fermer ce ticket ?", view=ConfirmClose(),
                                                ephemeral=True)


# ==================== OUVERTURE D'UN TICKET ====================
class TicketSelect(discord.ui.Select):
    def __init__(self):
        options = [discord.SelectOption(label=label, value=key, emoji=emoji)
                   for key, (label, emoji, _s, _c, _t) in TYPES.items()]
        super().__init__(placeholder="Sélectionner une catégorie", options=options,
                         min_values=1, max_values=1, custom_id="ticket_select", row=0)

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        retenir_panneau(interaction.message)
        # Remet la liste à zéro, sinon on ne peut pas re-choisir la même catégorie ensuite
        try:
            await interaction.message.edit(embed=panel_embed(), view=TicketPanelView())
        except discord.HTTPException:
            pass

        key = self.values[0]
        label, emoji, salon, color, toggle = TYPES[key]
        member, guild = interaction.user, interaction.guild

        if toggle and not config.get(key, True):
            return await interaction.followup.send(f"❌ {label} : actuellement fermé.", ephemeral=True)

        existant = ticket_ouvert(guild, member.id)
        if existant:
            return await interaction.followup.send(f"❌ Tu as déjà un ticket ouvert : {existant.mention}",
                                                   ephemeral=True)

        staff_roles = roles_acces(guild, key)
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member: ACCES_STAFF,
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True,
                                                  manage_channels=True, embed_links=True, attach_files=True),
        }
        for role in staff_roles:
            overwrites[role] = ACCES_STAFF

        category = guild.get_channel(CATEGORIES.get(key, 0))
        try:
            ticket = await guild.create_text_channel(
                name=f"{salon}-{member.name}",
                category=category if isinstance(category, discord.CategoryChannel) else None,
                overwrites=overwrites,
                topic=f"{emoji} Ticket {label} de {member.display_name} • {marqueur(member.id)}",
            )
        except discord.HTTPException as e:
            print(f"Erreur création ticket : {e!r}")
            return await interaction.followup.send(
                "❌ Impossible de créer le ticket. Préviens un admin (le bot a-t-il « Gérer les salons » ?).",
                ephemeral=True)

        await interaction.followup.send(f"✅ Ton ticket a été créé → {ticket.mention}", ephemeral=True)

        embed = discord.Embed(
            title=f"{emoji} Ticket {label}",
            description=(f"Bonjour {member.mention},\n"
                         "Un membre du staff va te répondre bientôt.\n"
                         "Pour fermer le ticket, clique sur le bouton ci-dessous."),
            color=color,
        )
        # Les mentions DANS un embed ne notifient personne : on les met dans le texte du message
        ping = " ".join([member.mention] + [r.mention for r in staff_roles])
        await ticket.send(content=ping, embed=embed, view=CloseTicketView())

        if key in QUESTIONNAIRES:
            titre, texte = QUESTIONNAIRES[key]
            await ticket.send(embed=discord.Embed(title=titre, description=texte, color=color))


# ==================== PANNEAU PUBLIC ====================
class TicketPanelView(discord.ui.View):
    """Panneau public : seulement la liste pour ouvrir un ticket."""

    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketSelect())


def retenir_panneau(message):
    """Retient où est le panneau public, pour le mettre à jour depuis le panneau staff."""
    if config.get("panel_msg") != message.id:
        config["panel_channel"], config["panel_msg"] = message.channel.id, message.id
        save_config()


async def refresh_panneau():
    channel = bot.get_channel(config.get("panel_channel") or 0)
    if not channel:
        return False
    try:
        await channel.get_partial_message(config["panel_msg"]).edit(embed=panel_embed(), view=TicketPanelView())
        return True
    except discord.HTTPException as e:
        print(f"Erreur mise à jour du panneau : {e!r}")
        return False


# ==================== PANNEAU STAFF ====================
def staff_embed():
    def etat(key):
        return "🟢 Ouvert" if config[key] else "🔴 Fermé"
    return discord.Embed(
        title="🛠️ Tickets - Panneau staff",
        description=("Clique pour ouvrir ou fermer une catégorie (admins seulement).\n\n"
                     f"**👤 Recrutement : {etat('recrutement')}**\n"
                     f"**🤝 Affilié : {etat('affilie')}**"),
        color=discord.Color.dark_gold(),
    )


class TicketStaffView(discord.ui.View):
    """Boutons ouvrir / fermer, à poster dans un salon privé avec /ticketpanneau."""

    def __init__(self):
        super().__init__(timeout=None)
        # Vert = ouvert, rouge = fermé
        for btn, key in ((self.toggle_recrutement, "recrutement"), (self.toggle_affilie, "affilie")):
            btn.style = discord.ButtonStyle.green if config[key] else discord.ButtonStyle.red

    async def basculer(self, interaction: discord.Interaction, key):
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("❌ Seul un admin peut faire ça.", ephemeral=True)
        config[key] = not config[key]
        save_config()
        # Ancien panneau public qui a encore ces boutons : il redevient un panneau sans boutons staff
        if any(getattr(c, "custom_id", None) == "ticket_select"
               for ligne in interaction.message.components for c in getattr(ligne, "children", [])):
            retenir_panneau(interaction.message)
            return await interaction.response.edit_message(embed=panel_embed(), view=TicketPanelView())
        await interaction.response.edit_message(embed=staff_embed(), view=TicketStaffView())
        if not await refresh_panneau():
            await interaction.followup.send(
                "⚠️ C'est changé, mais je ne trouve pas le panneau public : refais `/ticket` dans son salon.",
                ephemeral=True)

    @discord.ui.button(label="Recrutement", emoji="👤", custom_id="toggle_rec")
    async def toggle_recrutement(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.basculer(interaction, "recrutement")

    @discord.ui.button(label="Affilié", emoji="🤝", custom_id="toggle_aff")
    async def toggle_affilie(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.basculer(interaction, "affilie")


# ==================== COMMANDES ====================
# Attention : pour les commandes /, c'est app_commands qui vérifie les permissions.
# (@commands.has_permissions de l'ancien code ne marchait PAS : tout le monde pouvait les utiliser)
@bot.tree.command(name="ticket", description="Envoie le panneau Centre d'assistance")
@app_commands.guild_only()
@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def ticket_cmd(interaction: discord.Interaction):
    await interaction.response.send_message(embed=panel_embed(), view=TicketPanelView())
    retenir_panneau(await interaction.original_response())


@bot.tree.command(name="ticketpanneau", description="Poste ici le panneau staff (à faire dans un salon privé)")
@app_commands.guild_only()
@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def ticketpanneau(interaction: discord.Interaction):
    await interaction.response.send_message(embed=staff_embed(), view=TicketStaffView())


@bot.tree.command(name="setticketlog", description="Définit le salon actuel comme salon de logs des tickets")
@app_commands.guild_only()
@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def setticketlog(interaction: discord.Interaction):
    config["log_channel_id"] = interaction.channel.id
    save_config()
    await interaction.response.send_message(f"✅ Salon de logs défini sur {interaction.channel.mention}",
                                            ephemeral=True)


class AccesSelect(discord.ui.RoleSelect):
    """Choix des rôles qui voient les tickets d'un dossier."""

    def __init__(self, guild, key):
        self.key = key
        super().__init__(placeholder="Choisis le ou les rôles...", min_values=0, max_values=15,
                         default_values=roles_acces(guild, key)[:15])

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("❌ Admin seulement.", ephemeral=True)
        if any(r.is_default() for r in self.values):
            return await interaction.response.send_message(
                "❌ Pas @everyone : tout le serveur verrait les tickets. Rien n'a été changé.", ephemeral=True)
        await interaction.response.edit_message(content="⏳ Mise à jour des accès...", view=None)

        guild = interaction.guild
        apres = list(self.values)
        config[f"acces_{self.key}"] = [r.id for r in apres]
        save_config()

        # Applique aussi le changement aux tickets déjà ouverts
        faits = rates = 0
        for ch in tickets_du_dossier(guild, self.key):
            try:
                # Enlève tous les rôles qui ne sont plus choisis (sauf @everyone et les rôles de bots)
                for cible in list(ch.overwrites):
                    if (isinstance(cible, discord.Role) and cible not in apres
                            and not cible.is_default() and not cible.managed):
                        await ch.set_permissions(cible, overwrite=None)
                for role in apres:
                    await ch.set_permissions(role, overwrite=ACCES_STAFF)
                faits += 1
            except discord.HTTPException as e:
                print(f"Erreur accès #{ch.name} : {e!r}")
                rates += 1

        label, emoji, *_ = TYPES[self.key]
        noms = ", ".join(r.mention for r in apres) or "personne (seulement les admins et celui qui ouvre le ticket)"
        texte = f"✅ Tickets {emoji} **{label}** visibles par : {noms}\n{faits} ticket(s) déjà ouvert(s) mis à jour."
        if rates:
            texte += (f"\n⚠️ {rates} ticket(s) pas modifié(s) : donne au bot la permission **Gérer les rôles**, "
                      "puis refais la commande.")
        await interaction.edit_original_response(content=texte)


@bot.tree.command(name="ticketacces", description="Choisir quels rôles voient les tickets d'un dossier")
@app_commands.guild_only()
@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
@app_commands.describe(dossier="Le type de ticket à régler")
@app_commands.choices(dossier=[app_commands.Choice(name=v[0], value=k) for k, v in TYPES.items()])
async def ticketacces(interaction: discord.Interaction, dossier: app_commands.Choice[str]):
    view = discord.ui.View(timeout=180)
    view.add_item(AccesSelect(interaction.guild, dossier.value))
    await interaction.response.send_message(
        f"Quels rôles peuvent voir les tickets **{dossier.name}** ?\n"
        "Les rôles cochés remplacent les anciens. Les admins voient toujours tout.", view=view, ephemeral=True)


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error):
    if isinstance(error, app_commands.MissingPermissions):
        msg = "❌ Admin seulement."
    else:
        print(f"Erreur commande / : {error!r}")
        msg = "❌ Erreur interne, réessaie dans un instant."
    if interaction.response.is_done():
        await interaction.followup.send(msg, ephemeral=True)
    else:
        await interaction.response.send_message(msg, ephemeral=True)


@bot.event
async def on_ready():
    print(f"✅ {bot.user} est en ligne ! Config sauvegardée dans "
          f"{'PostgreSQL' if USE_DB else 'un fichier (perdu à chaque redéploiement Railway !)'}")


if __name__ == "__main__":
    token = os.getenv("TOKEN")
    if not token:
        print("❌ TOKEN non trouvé dans les variables d'environnement !")
    else:
        bot.run(token)
