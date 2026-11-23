import asyncio
import json
import os
import sqlite3
import traceback
from datetime import datetime, timezone, timedelta

import asyncpg
import discord
from discord import app_commands
from discord.ext import tasks

# ── Config ──────────────────────────────────────────────────────────────────
DATA_DIR = os.environ.get("DATA_DIR", os.path.dirname(os.path.abspath(__file__)))
DB_FILE  = os.path.join(DATA_DIR, "bot.db")

DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

NEUTRAL_SHIPS = [
    "BMS - Aquatipper",
    "BMS - Ironship",
    "BMS - Longhook",
    "BMS - Bowhead",
    "BMS - Bluefin",
    "Bellweather by VAC",
    "Das Krokodil by VAC",
]

COLONIAL_SHIPS = [
    "Strider",
    "K-81e \"Sombre\"",
    "Type B - \"Lucian\"",
    "Type C - \"Charon\"",
    "Poseidon",
    "Titan",
    "Conqueror",
    "AC-b \"Trident\"",
]

COLONIAL_PLANES = [
    "A51 Venti \"Daedalus\"",
    "Toxot-902 \"Blind Silver\"",
    "Mergo-4 \"Myrmidon\"",
    "V-1 Tzykalia",
    "V-5b Pegasus",
]

WARDEN_SHIPS = [
    "Rinnspeir Ornitier-Class Gunship",
    "68A-4 Ronan Fathomer",
    "81f-f Ronan Blackguard",
    "74b-1 Ronan Gunship",
    "Mercy",
    "Callahan",
    "Blacksteele",
    "Nakki",
]

WARDEN_PLANES = [
    "Luminary Mk. IV Herald",
    "Luminary Mk. II Harbinger",
    "Tulka I1.9 White Raven",
    "M925 Austringer Man-O-War",
    "Tulka P4 Welkinrive",
    "Rinnspeir Mk. I Zealot",
]

ALL_UNITS = sorted(
    set(NEUTRAL_SHIPS + COLONIAL_SHIPS + COLONIAL_PLANES + WARDEN_SHIPS + WARDEN_PLANES)
) + ["Other"]

# ── Unit Images ────────────────────────────────────────────────────────────────
# Map unit name → direct image URL for embed thumbnails.
# Add image URLs here as you gather them — leave blank to omit the thumbnail.
UNIT_IMAGES: dict[str, str] = {
    # ── Colonial Ships ──
    "Strider":              "https://foxhole.wiki.gg/images/thumb/StriderFront.jpg/1024px-StriderFront.jpg?68a3b1",
    "K-81e \"Sombre\"":    "https://foxhole.wiki.gg/images/K81eSombreFront.jpg",
    "Type B - \"Lucian\"": "https://foxhole.wiki.gg/images/Lucian_Front.jpg",
    "Type C - \"Charon\"": "https://foxhole.wiki.gg/images/thumb/Charon_Front.jpg/1280px-Charon_Front.jpg?4bc662",
    "Poseidon":             "https://foxhole.wiki.gg/images/PoseidonFront.jpg",
    "Titan":                "https://foxhole.wiki.gg/images/Titan.jpg",
    "Conqueror":            "https://foxhole.wiki.gg/images/thumb/ColonialDestroyerRender.png/1920px-ColonialDestroyerRender.png?2088ea",
    "AC-b \"Trident\"":    "https://foxhole.wiki.gg/images/ACbTrident.jpg",
    # ── Colonial Planes ──
    "A51 Venti \"Daedalus\"":      "https://foxhole.wiki.gg/images/A51_Venti_%E2%80%9CDaedalus%E2%80%9D_Render.jpg",
    "Toxot-902 \"Blind Silver\"":  "https://foxhole.wiki.gg/images/ToxotStripped.jpg",
    "Mergo-4 \"Myrmidon\"":        "https://foxhole.wiki.gg/images/Mergo-4_%E2%80%9CMyrmidon%E2%80%9D_Render.jpg",
    "V-1 Tzykalia":                "https://foxhole.wiki.gg/images/V-1_Tzykalia_Render.jpg",
    "V-5b Pegasus":                "https://foxhole.wiki.gg/images/V-5b_Pegasus_Render.jpg",
    # ── Warden Ships ──
    "Rinnspeir Ornitier-Class Gunship": "https://foxhole.wiki.gg/images/Ornitier_front.png",
    "68A-4 Ronan Fathomer":             "https://foxhole.wiki.gg/images/68A-4_Ronan_Fathomer_Render.jpg",
    "81f-f Ronan Blackguard":           "https://foxhole.wiki.gg/images/81f-f_Ronan_Blackguard_Render.jpg",
    "74b-1 Ronan Gunship":              "https://foxhole.wiki.gg/images/RonanFront_NavalUpdate.png",
    "Mercy":                            "https://foxhole.wiki.gg/images/WardenCarrierFront.jpg",
    "Callahan":                         "https://foxhole.wiki.gg/images/CallahanBattleship.jpg",
    "Blacksteele":                      "https://foxhole.wiki.gg/images/BlacksteeleRear.jpg",
    "Nakki":                            "https://foxhole.wiki.gg/images/NakkiScreenshot.jpg",
    # ── Warden Planes ──
    "Luminary Mk. IV Herald":       "https://foxhole.wiki.gg/images/Luminary_Mk._IV_Herald_Render.jpg",
    "Luminary Mk. II Harbinger":    "https://foxhole.wiki.gg/images/Luminary_Mk._II_Harbinger_Render.jpg",
    "Tulka I1.9 White Raven":       "https://foxhole.wiki.gg/images/Tulka_I1.9_White_Raven_Render.jpg",
    "M925 Austringer Man-O-War":    "https://foxhole.wiki.gg/images/M925_Austringer_Man-O-War_Render.jpg",
    "Tulka P4 Welkinrive":          "https://foxhole.wiki.gg/images/Tulka_P4_Welkinrive_Render.jpg",
    "Rinnspeir Mk. I Zealot":       "https://foxhole.wiki.gg/images/Rinnspeir_Mk._I_Zealot_Render.jpg",
    # ── Neutral Ships ──
    "BMS - Aquatipper":      "https://foxhole.wiki.gg/images/thumb/ScreenshotBarge.png/1280px-ScreenshotBarge.png?b5ac91",
    "BMS - Ironship":        "https://foxhole.wiki.gg/images/Freighter_ScreenshotTankLoaded.png",
    "BMS - Longhook":        "https://foxhole.wiki.gg/images/LonghookFront.png",
    "BMS - Bowhead":         "https://foxhole.wiki.gg/images/thumb/ResourceShip.jpg/1280px-ResourceShip.jpg?127e65",
    "BMS - Bluefin":         "https://foxhole.wiki.gg/images/thumb/StorageShip.jpg/1280px-StorageShip.jpg?879557",
    "Bellweather by VAC":    "https://foxhole.wiki.gg/images/BellweatherbyVACFront.jpg",
    "Das Krokodil by VAC":   "https://foxhole.wiki.gg/images/thumb/DasKrokodilbyVACFront.jpg/1024px-DasKrokodilbyVACFront.jpg?6221d3",
}


MAP_HEXES = [
    "Acrithia", "Allod's Bight", "Ash Fields", "Basin Sionnach",
    "Callahan's Passage", "Callum's Cape", "Clanshead Valley",
    "Deadlands", "Endless Shore", "Farranac Coast", "Fisherman's Row",
    "Godcrofts", "Great March", "Howl County", "Kalokai", "King's Cage",
    "Kuura Strand", "Loch Mór", "Lykos Isle", "Marban Hallow",
    "Morgen's Crossing", "Nevish Line", "Oarbreaker Isles", "Olavis Wake",
    "Onyx", "Origin", "Palantine Berm", "Pari Peak", "Piper's Enclave",
    "Reaching Trail", "Reaver's Pass", "Red River", "Sableport",
    "Shackled Chasm", "Speaking Woods", "Stema Landing", "Stlican Shelf",
    "Stonecradle", "Tempest Island", "Terminus", "The Clahstra",
    "The Drowned Vale", "The Fingers", "The Gutter", "The Heartlands",
    "The Linn of Mercy", "The Moors", "Tyrant Foothills", "Umbral Wildwood",
    "Viper Pit", "Weathered Expanse", "Westgate", "Wresta",
]


# ── Database (kills / losses / config — SQLite) ─────────────────────────────────
REPORT_TABLES = {"kill": "kills", "loss": "losses"}


def db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS config (
                key   TEXT PRIMARY KEY,
                value TEXT
            );
            INSERT OR IGNORE INTO config VALUES ('war_number',        '1');
            INSERT OR IGNORE INTO config VALUES ('report_channel_id', NULL);
            INSERT OR IGNORE INTO config VALUES ('allowed_role_id',   NULL);
            INSERT OR IGNORE INTO config VALUES ('allowed_role_name', 'officer');

            CREATE TABLE IF NOT EXISTS kills (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                reporter_id   INTEGER NOT NULL,
                reporter_name TEXT    NOT NULL,
                unit          TEXT    NOT NULL,
                quantity      INTEGER NOT NULL DEFAULT 1,
                location      TEXT    NOT NULL,
                crew          TEXT    NOT NULL DEFAULT '[]',
                notes         TEXT             DEFAULT '',
                war           INTEGER NOT NULL,
                timestamp     TEXT    NOT NULL
            );

            CREATE TABLE IF NOT EXISTS losses (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                reporter_id   INTEGER NOT NULL,
                reporter_name TEXT    NOT NULL,
                unit          TEXT    NOT NULL,
                quantity      INTEGER NOT NULL DEFAULT 1,
                location      TEXT    NOT NULL,
                crew          TEXT    NOT NULL DEFAULT '[]',
                notes         TEXT             DEFAULT '',
                war           INTEGER NOT NULL,
                timestamp     TEXT    NOT NULL
            );
        """)
    _load_cfg()


# Config is tiny and only this process writes it, so keep it in memory instead of
# hitting SQLite on every command/permission check.
_cfg_cache: dict[str, str | None] = {}


def _load_cfg():
    with db() as conn:
        rows = conn.execute("SELECT key, value FROM config").fetchall()
    _cfg_cache.clear()
    _cfg_cache.update({r["key"]: r["value"] for r in rows})


def get_cfg(key: str, default=None):
    value = _cfg_cache.get(key)
    return default if value is None else value


def set_cfg(key: str, value):
    value = None if value is None else str(value)
    with db() as conn:
        conn.execute("INSERT OR REPLACE INTO config(key, value) VALUES (?, ?)", (key, value))
    _cfg_cache[key] = value


def get_war() -> int:
    return int(get_cfg("war_number", "1"))


def add_entry(kind: str, reporter_id: int, reporter_name: str, unit: str, quantity: int,
              location: str, crew: list, notes: str, war: int, timestamp: str):
    with db() as conn:
        conn.execute(
            f"INSERT INTO {REPORT_TABLES[kind]} "
            "(reporter_id,reporter_name,unit,quantity,location,crew,notes,war,timestamp) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (reporter_id, reporter_name, unit, quantity, location, json.dumps(crew), notes, war, timestamp),
        )


def get_user_stats(war: int, uid: int) -> tuple[int, int, list[dict]]:
    """(total kills, total losses, up to 5 most recent kills) credited to a crew member.
    Only explicitly tagged crew count — the reporter does not get automatic credit."""
    crew_match = "FROM {t} e, json_each(e.crew) c WHERE e.war=? AND json_extract(c.value, '$.id')=?"
    with db() as conn:
        kills = conn.execute(
            f"SELECT COALESCE(SUM(e.quantity), 0) {crew_match.format(t='kills')}", (war, uid)
        ).fetchone()[0]
        losses = conn.execute(
            f"SELECT COALESCE(SUM(e.quantity), 0) {crew_match.format(t='losses')}", (war, uid)
        ).fetchone()[0]
        recent = conn.execute(
            f"SELECT e.quantity, e.unit, e.location {crew_match.format(t='kills')} ORDER BY e.id DESC LIMIT 5",
            (war, uid),
        ).fetchall()
    return kills, losses, [dict(r) for r in reversed(recent)]


def get_leaderboard(war: int, limit: int = 10) -> list[dict]:
    with db() as conn:
        rows = conn.execute(
            """SELECT json_extract(c.value, '$.id')   AS uid,
                      json_extract(c.value, '$.name') AS name,
                      SUM(CASE WHEN e.kind='kill' THEN e.quantity ELSE 0 END) AS kills,
                      SUM(CASE WHEN e.kind='loss' THEN e.quantity ELSE 0 END) AS losses,
                      MIN(e.seq) AS first_seen
               FROM (SELECT 'kill' AS kind, quantity, crew, id AS seq FROM kills  WHERE war=?
                     UNION ALL
                     SELECT 'loss' AS kind, quantity, crew, id AS seq FROM losses WHERE war=?) e,
                    json_each(e.crew) c
               GROUP BY uid
               ORDER BY kills DESC, first_seen
               LIMIT ?""",
            (war, war, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def get_war_summary(war: int) -> dict:
    with db() as conn:
        k = conn.execute("SELECT COUNT(*), COALESCE(SUM(quantity), 0) FROM kills  WHERE war=?", (war,)).fetchone()
        l = conn.execute("SELECT COUNT(*), COALESCE(SUM(quantity), 0) FROM losses WHERE war=?", (war,)).fetchone()
        top = conn.execute(
            "SELECT unit FROM kills WHERE war=? GROUP BY unit ORDER BY SUM(quantity) DESC, MIN(id) LIMIT 1",
            (war,),
        ).fetchone()
    return {
        "kill_reports": k[0], "total_kills": k[1],
        "loss_reports": l[0], "total_losses": l[1],
        "top_kill": top[0] if top else "N/A",
    }


def get_recent_by_reporter(reporter_id: int, limit: int = 5) -> list[dict]:
    with db() as conn:
        rows = conn.execute(
            """SELECT *, 'kill' AS type FROM kills  WHERE reporter_id=?
               UNION ALL
               SELECT *, 'loss' AS type FROM losses WHERE reporter_id=?
               ORDER BY timestamp DESC LIMIT ?""",
            (reporter_id, reporter_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_entry(kind: str, entry_id: int, reporter_id: int):
    # reporter_id check: users can only ever delete entries they filed themselves.
    with db() as conn:
        conn.execute(f"DELETE FROM {REPORT_TABLES[kind]} WHERE id=? AND reporter_id=?", (entry_id, reporter_id))


def clear_all_entries():
    with db() as conn:
        conn.execute("DELETE FROM kills")
        conn.execute("DELETE FROM losses")


# ── Shared helpers ────────────────────────────────────────────────────────────
def officer_only():
    async def predicate(interaction: discord.Interaction) -> bool:
        member = interaction.user
        if not isinstance(member, discord.Member):
            raise app_commands.NoPrivateMessage()
        role_id = get_cfg("allowed_role_id")
        if role_id:
            if any(r.id == int(role_id) for r in member.roles):
                return True
        else:
            role_name = get_cfg("allowed_role_name", "officer").lower()
            if any(r.name.lower() == role_name for r in member.roles):
                return True
        raise app_commands.CheckFailure("missing_role")
    return app_commands.check(predicate)


async def send_ephemeral(interaction: discord.Interaction, content: str, **kwargs):
    """Reply ephemerally whether or not the interaction has already been responded to/deferred."""
    if interaction.response.is_done():
        await interaction.followup.send(content, ephemeral=True, **kwargs)
    else:
        await interaction.response.send_message(content, ephemeral=True, **kwargs)


def missing_post_perms_msg(channel) -> str:
    return (
        f"⚠️ I don't have permission to post in {channel.mention}. "
        "Give me **View Channel**, **Send Messages**, and **Embed Links** permissions there"
    )


def get_report_channel(interaction: discord.Interaction):
    channel_id = get_cfg("report_channel_id")
    if channel_id:
        channel = interaction.client.get_channel(int(channel_id))
        if channel:
            return channel
    return interaction.channel


# ── Bot setup ─────────────────────────────────────────────────────────────────
class NavyBot(discord.Client):
    def __init__(self):
        # Never let user-supplied text (names, notes) trigger @everyone/@here/role pings.
        # The one intentional ping (stockpile warning role) opts in explicitly.
        super().__init__(intents=discord.Intents.default(), allowed_mentions=discord.AllowedMentions.none())
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        # Runs once per process (unlike on_ready, which fires on every gateway reconnect).
        init_db()
        if DATABASE_URL:
            await self._setup_stockpiles()
        else:
            print("[stockpile] DATABASE_URL not set — stockpile timer feature disabled.")
        await self.tree.sync()

    async def _setup_stockpiles(self):
        attempts = 5
        for attempt in range(1, attempts + 1):
            try:
                await init_stockpile_db()
                rows = await list_all_active_stockpiles()
                break
            except (OSError, asyncpg.PostgresError) as e:
                if attempt == attempts:
                    raise
                print(f"[stockpile] database not ready ({e}); retrying ({attempt}/{attempts})…")
                await asyncio.sleep(5 * attempt)
        # Re-attach the buttons on every existing stockpile post so they keep working.
        for row in rows:
            view = StockpileResetView(row["id"])
            if row["message_id"]:
                self.add_view(view, message_id=row["message_id"])
            else:
                self.add_view(view)
        check_stockpiles.start()

    async def on_ready(self):
        print(f"Logged in as {self.user} — slash commands synced.")


bot  = NavyBot()
tree = bot.tree


# ── Global error handler ──────────────────────────────────────────────────────
@tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    # Order matters: MissingPermissions and NoPrivateMessage are subclasses of CheckFailure.
    if isinstance(error, app_commands.MissingPermissions):
        message = "❌ You need Administrator permission to use this command."
    elif isinstance(error, app_commands.NoPrivateMessage):
        message = "❌ This command can only be used in a server."
    elif isinstance(error, app_commands.CheckFailure):
        message = f"❌ You need the **{get_cfg('allowed_role_name', 'officer')}** role to use this command."
    else:
        name = interaction.command.qualified_name if interaction.command else "?"
        print(f"[error] /{name} failed:")
        traceback.print_exception(type(error), error, error.__traceback__)
        message = "⚠️ Something went wrong running that command. Please try again."
    try:
        await send_ephemeral(interaction, message)
    except discord.HTTPException:
        pass


# ── Kill / loss reports ───────────────────────────────────────────────────────
REPORT_KINDS = {
    "kill": {"title": "☠  {qty}{unit} — KILL CONFIRMED", "where": "Eliminated in", "color": 0x4b5320, "ack": "✅ Kill logged!"},
    "loss": {"title": "⚰  {qty}{unit} — UNIT LOST",      "where": "Lost in",       "color": 0x6b1a1a, "ack": "✅ Loss logged."},
}

UnitArg     = app_commands.Range[str, 1, 100]
HexArg      = app_commands.Range[str, 1, 100]
NotesArg    = app_commands.Range[str, 1, 1000]
QuantityArg = app_commands.Range[int, 1, 1000]


def build_report_embed(kind: str, unit: str, quantity: int, hex: str, war: int,
                       crew_list: list, notes: str, filed_by: str) -> discord.Embed:
    spec = REPORT_KINDS[kind]
    qty_label = f"{quantity}× " if quantity != 1 else ""
    desc = f"{spec['where']} **{hex}**"
    if crew_list:
        desc += "\n👥 " + " ".join(f"<@{c['id']}>" for c in crew_list)
    if notes:
        desc += f"\n*{notes}*"
    embed = discord.Embed(title=spec["title"].format(qty=qty_label, unit=unit), description=desc, color=spec["color"])
    img_url = UNIT_IMAGES.get(unit)
    if img_url:
        embed.set_thumbnail(url=img_url)
    embed.set_footer(text=f"Filed by {filed_by}  ·  OFFICE OF NAVAL INTELLIGENCE  ·  War #{war}")
    embed.timestamp = datetime.now(timezone.utc)
    return embed


async def file_report(interaction: discord.Interaction, kind: str, unit: str, hex: str,
                      quantity: int, notes: str | None, crew: list[discord.Member | None]):
    war = get_war()
    crew_list = [
        {"id": m.id, "name": str(m), "display_name": m.display_name}
        for m in crew if m is not None
    ]
    add_entry(
        kind,
        reporter_id=interaction.user.id,
        reporter_name=str(interaction.user),
        unit=unit, quantity=quantity, location=hex,
        crew=crew_list, notes=notes or "", war=war,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    embed = build_report_embed(kind, unit, quantity, hex, war, crew_list, notes or "", interaction.user.display_name)
    await interaction.response.send_message(REPORT_KINDS[kind]["ack"], ephemeral=True)
    channel = get_report_channel(interaction)
    try:
        await channel.send(embed=embed)
    except discord.Forbidden:
        await interaction.followup.send(
            missing_post_perms_msg(channel) + ", or an admin can run `/set_channel` in a channel I can access.",
            ephemeral=True,
        )


async def unit_autocomplete(_i: discord.Interaction, current: str):
    current = current.lower()
    return [app_commands.Choice(name=u, value=u) for u in ALL_UNITS if current in u.lower()][:25]


async def hex_autocomplete(_i: discord.Interaction, current: str):
    current = current.lower()
    return [app_commands.Choice(name=h, value=h) for h in MAP_HEXES if current in h.lower()][:25]


CREW_DOCS = {f"crew{i}": f"Crew member {i}" for i in range(1, 6)}


@tree.command(name="kill", description="Report a kill for your regiment")
@app_commands.guild_only()
@app_commands.describe(
    unit="Unit you killed",
    hex="Map hex where the kill occurred",
    quantity="Number destroyed (default: 1)",
    notes="Battle notes (optional)",
    **CREW_DOCS,
)
@app_commands.autocomplete(unit=unit_autocomplete, hex=hex_autocomplete)
@officer_only()
async def kill_cmd(
    interaction: discord.Interaction,
    unit: UnitArg, hex: HexArg,
    quantity: QuantityArg = 1,
    notes: NotesArg = None,
    crew1: discord.Member = None,
    crew2: discord.Member = None,
    crew3: discord.Member = None,
    crew4: discord.Member = None,
    crew5: discord.Member = None,
):
    await file_report(interaction, "kill", unit, hex, quantity, notes, [crew1, crew2, crew3, crew4, crew5])


@tree.command(name="loss", description="Report a loss for your regiment")
@app_commands.guild_only()
@app_commands.describe(
    unit="Unit that was lost",
    hex="Map hex where the loss occurred",
    quantity="Number lost (default: 1)",
    notes="Battle notes (optional)",
    **CREW_DOCS,
)
@app_commands.autocomplete(unit=unit_autocomplete, hex=hex_autocomplete)
@officer_only()
async def loss_cmd(
    interaction: discord.Interaction,
    unit: UnitArg, hex: HexArg,
    quantity: QuantityArg = 1,
    notes: NotesArg = None,
    crew1: discord.Member = None,
    crew2: discord.Member = None,
    crew3: discord.Member = None,
    crew4: discord.Member = None,
    crew5: discord.Member = None,
):
    await file_report(interaction, "loss", unit, hex, quantity, notes, [crew1, crew2, crew3, crew4, crew5])


def kl_ratio(kills: int, losses: int) -> str:
    return f"{kills / losses:.2f}" if losses else "∞"


@tree.command(name="stats", description="Show your personal kill/loss stats this war")
@app_commands.guild_only()
@officer_only()
async def stats_cmd(interaction: discord.Interaction):
    war = get_war()
    total_kills, total_losses, recent = get_user_stats(war, interaction.user.id)

    embed = discord.Embed(
        title=f"📊 Stats for {interaction.user.display_name}",
        description=f"War #{war}", color=discord.Color.blurple(),
    )
    embed.add_field(name="💀 Kills",   value=str(total_kills),  inline=True)
    embed.add_field(name="⚰️ Losses", value=str(total_losses), inline=True)
    embed.add_field(name="K/D",        value=kl_ratio(total_kills, total_losses), inline=True)
    if recent:
        embed.add_field(
            name="Recent Kills",
            value="\n".join(f"`{k['quantity']}x {k['unit']}` @ {k['location']}" for k in recent),
            inline=False,
        )
    await interaction.response.send_message(embed=embed, ephemeral=True)


@tree.command(name="leaderboard", description="Show regiment kill leaderboard for current war")
@app_commands.guild_only()
@officer_only()
async def leaderboard_cmd(interaction: discord.Interaction):
    war = get_war()
    medals = ["🥇", "🥈", "🥉"]
    lines = [
        f"{medals[i] if i < 3 else f'`#{i+1}`'} **{p['name']}** — {p['kills']}/{p['losses']} K/L"
        for i, p in enumerate(get_leaderboard(war))
    ]
    embed = discord.Embed(title=f"🏆 Kill Leaderboard — War #{war}", color=discord.Color.gold())
    embed.description = "\n".join(lines) if lines else "No kills reported yet this war."
    embed.set_footer(text="Tag crew members in /kill and /loss to earn credit")
    await interaction.response.send_message(embed=embed)


@tree.command(name="war_summary", description="Full regiment summary for the current war")
@app_commands.guild_only()
@officer_only()
async def war_summary_cmd(interaction: discord.Interaction):
    war = get_war()
    s = get_war_summary(war)
    embed = discord.Embed(title=f"⚔️ Regiment War Summary — War #{war}", color=discord.Color.orange())
    embed.add_field(name="Total Kills",      value=str(s["total_kills"]),  inline=True)
    embed.add_field(name="Total Losses",     value=str(s["total_losses"]), inline=True)
    embed.add_field(name="K/L Ratio",        value=kl_ratio(s["total_kills"], s["total_losses"]), inline=True)
    embed.add_field(name="Most Hunted Unit", value=s["top_kill"], inline=True)
    embed.add_field(
        name="Engagements",
        value=f"{s['kill_reports']} kills | {s['loss_reports']} losses reported",
        inline=False,
    )
    await interaction.response.send_message(embed=embed)


# ── Admin: war number / channel / role ────────────────────────────────────────
def admin_command(func):
    """Hide from non-admins in the command picker, block DMs, and enforce server-side."""
    func = app_commands.checks.has_permissions(administrator=True)(func)
    func = app_commands.default_permissions(administrator=True)(func)
    return app_commands.guild_only()(func)


@tree.command(name="new_war", description="[Admin] Archive current war and start a new one")
@admin_command
async def new_war_cmd(interaction: discord.Interaction):
    old_war = get_war()
    set_cfg("war_number", old_war + 1)
    await interaction.response.send_message(
        f"✅ War #{old_war} archived. **War #{old_war + 1}** has begun! Previous stats are preserved.",
    )


class ConfirmWipeView(discord.ui.View):
    def __init__(self, number: int, old_war: int):
        super().__init__(timeout=60)
        self.number = number
        self.old_war = old_war

    @discord.ui.button(label="Yes, wipe everything", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, _button: discord.ui.Button):
        set_cfg("war_number", self.number)
        clear_all_entries()
        self.stop()
        await interaction.response.edit_message(
            content=f"✅ War number set to **#{self.number}** (was #{self.old_war}). "
                    "All kill/loss data from every war has been wiped.",
            view=None,
        )

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, _button: discord.ui.Button):
        self.stop()
        await interaction.response.edit_message(content="Cancelled — nothing was changed.", view=None)


@tree.command(name="set_war", description="[Admin] Set the war number directly and optionally clear all data")
@app_commands.describe(
    number="The war number to set (e.g. 132)",
    clear="Wipe ALL existing kill/loss data from every war (default: False)",
)
@admin_command
async def set_war_cmd(interaction: discord.Interaction, number: app_commands.Range[int, 1, 100000], clear: bool = False):
    old_war = get_war()
    if clear:
        await interaction.response.send_message(
            f"⚠️ This will set the war number to **#{number}** and permanently delete **every** kill and "
            "loss entry from **all** wars. This can't be undone. Are you sure?",
            view=ConfirmWipeView(number, old_war),
            ephemeral=True,
        )
        return
    set_cfg("war_number", number)
    await interaction.response.send_message(
        f"✅ War number set to **#{number}** (was #{old_war}). Existing data preserved.", ephemeral=True,
    )


@tree.command(name="set_channel", description="[Admin] Set this channel as the kill/loss report channel")
@admin_command
async def set_channel_cmd(interaction: discord.Interaction):
    set_cfg("report_channel_id", interaction.channel_id)
    await interaction.response.send_message(
        f"✅ Kill/loss reports will now be posted to {interaction.channel.mention}.", ephemeral=True,
    )


@tree.command(name="set_role", description="[Admin] Set the role required to use kill/loss commands")
@app_commands.describe(role="The role to allow (default: officer)")
@admin_command
async def set_role_cmd(interaction: discord.Interaction, role: discord.Role):
    set_cfg("allowed_role_id",   role.id)
    set_cfg("allowed_role_name", role.name)
    await interaction.response.send_message(
        f"✅ Only members with {role.mention} can now use kill/loss commands.", ephemeral=True,
    )


# ── Delete entry UI ───────────────────────────────────────────────────────────
class DeleteSelect(discord.ui.Select):
    def __init__(self, entries: list[dict]):
        options = []
        for e in entries:
            kind  = "💀 Kill" if e["type"] == "kill" else "⚰️ Loss"
            label = f"{kind}: {e['quantity']}x {e['unit']} @ {e['location']}"
            options.append(discord.SelectOption(
                label=label[:100],
                value=f"{e['type']}:{e['id']}",
                description=f"War #{e['war']} • {e['timestamp'][:10]}",
            ))
        super().__init__(placeholder="Select the entry to delete…", options=options)

    async def callback(self, interaction: discord.Interaction):
        kind, entry_id = self.values[0].split(":", 1)
        if kind not in REPORT_TABLES:
            return
        delete_entry(kind, int(entry_id), interaction.user.id)
        await interaction.response.edit_message(
            content=f"✅ {kind.capitalize()} entry deleted.", view=None,
        )


class DeleteView(discord.ui.View):
    def __init__(self, entries: list[dict]):
        super().__init__(timeout=60)
        self.add_item(DeleteSelect(entries))


@tree.command(name="delete", description="Delete one of your recent kill/loss entries")
@app_commands.guild_only()
@officer_only()
async def delete_cmd(interaction: discord.Interaction):
    entries = get_recent_by_reporter(interaction.user.id, limit=5)
    if not entries:
        await interaction.response.send_message("You have no recent entries to delete.", ephemeral=True)
        return
    await interaction.response.send_message(
        "Select the entry you want to remove:", view=DeleteView(entries), ephemeral=True,
    )


# ── Stockpile timers: Postgres layer ───────────────────────────────────────────
# NOTE: existing stockpiles live in these tables. Only ever make additive, re-runnable
# changes here (ADD COLUMN IF NOT EXISTS, etc.) — never rename or drop anything.
PG_POOL: asyncpg.Pool | None = None

STOCKPILE_SCHEMA = """
    CREATE TABLE IF NOT EXISTS guild_settings (
        guild_id             BIGINT PRIMARY KEY,
        default_warn_role_id BIGINT,
        stockpile_channel_id BIGINT
    );

    CREATE TABLE IF NOT EXISTS stockpiles (
        id                   SERIAL PRIMARY KEY,
        guild_id             BIGINT NOT NULL,
        channel_id           BIGINT NOT NULL,
        message_id           BIGINT,
        name                 TEXT NOT NULL,
        location             TEXT NOT NULL DEFAULT '',
        access_code          TEXT NOT NULL DEFAULT '',
        duration_hours       REAL NOT NULL DEFAULT 48,
        warn_threshold_hours REAL NOT NULL DEFAULT 6,
        warn_repeat_minutes  INT,
        warn_role_id         BIGINT,
        last_reset_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
        reset_by_id          BIGINT,
        reset_by_name        TEXT,
        status               TEXT NOT NULL DEFAULT 'ok',
        last_warned_at       TIMESTAMPTZ,
        active               BOOLEAN NOT NULL DEFAULT TRUE
    );

    CREATE TABLE IF NOT EXISTS stockpile_log (
        id           SERIAL PRIMARY KEY,
        stockpile_id INT NOT NULL REFERENCES stockpiles(id),
        actor_id     BIGINT NOT NULL,
        actor_name   TEXT NOT NULL,
        action       TEXT NOT NULL,
        at           TIMESTAMPTZ NOT NULL DEFAULT now()
    );

    -- Migrations for columns added after the initial release (safe to re-run).
    ALTER TABLE guild_settings ADD COLUMN IF NOT EXISTS stockpile_channel_id BIGINT;
    ALTER TABLE stockpiles ADD COLUMN IF NOT EXISTS location    TEXT NOT NULL DEFAULT '';
    ALTER TABLE stockpiles ADD COLUMN IF NOT EXISTS access_code TEXT NOT NULL DEFAULT '';
"""


async def get_pool() -> asyncpg.Pool:
    global PG_POOL
    if PG_POOL is None:
        PG_POOL = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=5)
    return PG_POOL


async def init_stockpile_db():
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(STOCKPILE_SCHEMA)


async def create_stockpile(guild_id: int, channel_id: int, name: str, location: str, access_code: str,
                           duration_hours: float, warn_threshold_hours: float, warn_repeat_minutes: int | None,
                           warn_role_id: int | None, actor_id: int, actor_name: str) -> dict:
    pool = await get_pool()
    async with pool.acquire() as conn, conn.transaction():
        row = await conn.fetchrow(
            """INSERT INTO stockpiles
                   (guild_id, channel_id, name, location, access_code,
                    duration_hours, warn_threshold_hours, warn_repeat_minutes, warn_role_id)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9) RETURNING *""",
            guild_id, channel_id, name, location, access_code,
            duration_hours, warn_threshold_hours, warn_repeat_minutes, warn_role_id,
        )
        await conn.execute(
            "INSERT INTO stockpile_log (stockpile_id, actor_id, actor_name, action) VALUES ($1,$2,$3,'created')",
            row["id"], actor_id, actor_name,
        )
    return dict(row)


async def set_message_id(stockpile_id: int, message_id: int):
    pool = await get_pool()
    await pool.execute("UPDATE stockpiles SET message_id=$1 WHERE id=$2", message_id, stockpile_id)


async def get_stockpile(stockpile_id: int) -> dict | None:
    pool = await get_pool()
    row = await pool.fetchrow("SELECT * FROM stockpiles WHERE id=$1", stockpile_id)
    return dict(row) if row else None


async def list_stockpiles(guild_id: int) -> list[dict]:
    pool = await get_pool()
    rows = await pool.fetch(
        "SELECT * FROM stockpiles WHERE guild_id=$1 AND active=TRUE ORDER BY name", guild_id,
    )
    return [dict(r) for r in rows]


async def list_all_active_stockpiles() -> list[dict]:
    pool = await get_pool()
    rows = await pool.fetch("SELECT * FROM stockpiles WHERE active=TRUE")
    return [dict(r) for r in rows]


async def reset_stockpile(stockpile_id: int, user_id: int, user_name: str) -> dict | None:
    """Resets the timer and logs it atomically. Returns the updated row, or None if the
    stockpile is no longer active."""
    pool = await get_pool()
    async with pool.acquire() as conn, conn.transaction():
        row = await conn.fetchrow(
            """UPDATE stockpiles
               SET last_reset_at=now(), reset_by_id=$1, reset_by_name=$2, status='ok', last_warned_at=NULL
               WHERE id=$3 AND active=TRUE
               RETURNING *""",
            user_id, user_name, stockpile_id,
        )
        if row is None:
            return None
        await conn.execute(
            "INSERT INTO stockpile_log (stockpile_id, actor_id, actor_name, action) VALUES ($1,$2,$3,'reset')",
            stockpile_id, user_id, user_name,
        )
    return dict(row)


async def remove_stockpile(stockpile_id: int):
    pool = await get_pool()
    await pool.execute("UPDATE stockpiles SET active=FALSE WHERE id=$1", stockpile_id)


async def perform_stockpile_removal(stockpile_id: int, actor_id: int, actor_name: str) -> dict | None:
    """Soft-deletes a stockpile and logs the removal atomically. Returns the removed row,
    or None if it was already inactive."""
    pool = await get_pool()
    async with pool.acquire() as conn, conn.transaction():
        row = await conn.fetchrow(
            "UPDATE stockpiles SET active=FALSE WHERE id=$1 AND active=TRUE RETURNING *", stockpile_id,
        )
        if row is None:
            return None
        await conn.execute(
            "INSERT INTO stockpile_log (stockpile_id, actor_id, actor_name, action) VALUES ($1,$2,$3,'removed')",
            stockpile_id, actor_id, actor_name,
        )
    return dict(row)


async def update_watch_state(stockpile_id: int, status: str, warned: bool):
    pool = await get_pool()
    if warned:
        await pool.execute("UPDATE stockpiles SET status=$1, last_warned_at=now() WHERE id=$2", status, stockpile_id)
    else:
        await pool.execute("UPDATE stockpiles SET status=$1 WHERE id=$2", status, stockpile_id)


async def get_history(stockpile_id: int, limit: int = 10) -> list[dict]:
    pool = await get_pool()
    rows = await pool.fetch(
        "SELECT * FROM stockpile_log WHERE stockpile_id=$1 ORDER BY at DESC LIMIT $2",
        stockpile_id, limit,
    )
    return [dict(r) for r in rows]


async def get_guild_settings(guild_id: int) -> dict:
    pool = await get_pool()
    row = await pool.fetchrow("SELECT * FROM guild_settings WHERE guild_id=$1", guild_id)
    return dict(row) if row else {}


async def upsert_guild_setting(guild_id: int, column: str, value: int):
    assert column in ("default_warn_role_id", "stockpile_channel_id")
    pool = await get_pool()
    await pool.execute(
        f"""INSERT INTO guild_settings (guild_id, {column}) VALUES ($1,$2)
            ON CONFLICT (guild_id) DO UPDATE SET {column}=$2""",
        guild_id, value,
    )


# ── Stockpile timers: helpers ───────────────────────────────────────────────────
NO_STOCKPILE_CHANNEL_MSG = (
    "⚠️ No stockpile channel has been configured yet. An admin needs to run `/stockpile set_channel` first."
)


def stockpile_expires_at(row: dict) -> datetime:
    return row["last_reset_at"] + timedelta(hours=row["duration_hours"])


async def ensure_db_available(interaction: discord.Interaction) -> bool:
    if not DATABASE_URL:
        await interaction.response.send_message(
            "⚠️ Stockpile tracking isn't configured yet — an admin needs to attach a Postgres "
            "database (`DATABASE_URL`) to this bot on Railway.",
            ephemeral=True,
        )
        return False
    return True


async def require_stockpile_channel(interaction: discord.Interaction) -> bool:
    """Confirms a stockpile channel is configured and the command is being run inside it —
    this is what keeps access codes restricted to whoever has access to that channel.
    Sends an error and returns False if either check fails."""
    channel_id = (await get_guild_settings(interaction.guild_id)).get("stockpile_channel_id")
    if not channel_id:
        await interaction.response.send_message(NO_STOCKPILE_CHANNEL_MSG, ephemeral=True)
        return False
    if interaction.channel_id != channel_id:
        await interaction.response.send_message(f"❌ This command can only be used in <#{channel_id}>.", ephemeral=True)
        return False
    return True


async def edit_stockpile_message(row: dict, **kwargs):
    """Edits a stockpile's tracked post without first fetching it. Silently ignores posts
    that were deleted or that the bot can no longer access."""
    if not row["message_id"]:
        return
    msg = bot.get_partial_messageable(row["channel_id"]).get_partial_message(row["message_id"])
    try:
        await msg.edit(**kwargs)
    except (discord.NotFound, discord.Forbidden):
        pass


# ── Stockpile timers: embed & button ────────────────────────────────────────────
STOCKPILE_STATUS_EMOJI = {"ok": "🟢", "warning": "🟡", "expired": "🔴"}
STOCKPILE_STATUS_COLOR = {
    "ok":      discord.Color.green(),
    "warning": discord.Color.gold(),
    "expired": discord.Color.red(),
}


def build_stockpile_embed(row: dict) -> discord.Embed:
    expires_unix = int(stockpile_expires_at(row).timestamp())
    status = row["status"]

    embed = discord.Embed(
        title=f"📦 {row['name']}",
        color=STOCKPILE_STATUS_COLOR.get(status, discord.Color.greyple()),
    )
    embed.add_field(
        name="Status",
        value=f"{STOCKPILE_STATUS_EMOJI.get(status, '⚪')} {status.upper()}",
        inline=True,
    )
    embed.add_field(name="📍 Location", value=row["location"] or "—", inline=True)
    embed.add_field(name="🔑 Access Code", value=f"`{row['access_code']}`" if row["access_code"] else "—", inline=True)
    embed.add_field(name="⏳ Expires", value=f"<t:{expires_unix}:R>", inline=True)
    if row["reset_by_id"]:
        reset_unix = int(row["last_reset_at"].timestamp())
        embed.add_field(
            name="Last Reset",
            value=f"<@{row['reset_by_id']}> · <t:{reset_unix}:R>",
            inline=False,
        )
    embed.set_footer(text=f"Stockpile #{row['id']} · Press the button below after refreshing it in-game")
    return embed


def build_removed_embed(name: str) -> discord.Embed:
    return discord.Embed(
        title=f"📦 {name} — REMOVED",
        description="No longer being tracked.",
        color=discord.Color.greyple(),
    )


class StockpileResetView(discord.ui.View):
    # IMPORTANT: the custom_ids below are baked into every stockpile post already in
    # Discord. Changing them will break the buttons on all existing stockpiles.
    def __init__(self, stockpile_id: int):
        super().__init__(timeout=None)
        self.stockpile_id = stockpile_id

        reset_button = discord.ui.Button(
            label="Reset Timer",
            emoji="🔄",
            style=discord.ButtonStyle.success,
            custom_id=f"stockpile_reset:{stockpile_id}",
        )
        reset_button.callback = self.on_reset
        self.add_item(reset_button)

        delete_button = discord.ui.Button(
            label="Delete",
            emoji="🗑️",
            style=discord.ButtonStyle.danger,
            custom_id=f"stockpile_delete:{stockpile_id}",
        )
        delete_button.callback = self.on_delete
        self.add_item(delete_button)

    async def on_reset(self, interaction: discord.Interaction):
        try:
            row = await reset_stockpile(self.stockpile_id, interaction.user.id, str(interaction.user))
        except Exception as e:
            print(f"[stockpile] reset failed for #{self.stockpile_id}: {e}")
            await send_ephemeral(interaction, "⚠️ Something went wrong resetting this timer.")
            return
        if row is None:
            await interaction.response.send_message("This stockpile is no longer tracked.", ephemeral=True)
            return
        await interaction.response.edit_message(embed=build_stockpile_embed(row), view=self)

    async def on_delete(self, interaction: discord.Interaction):
        if not isinstance(interaction.user, discord.Member) or not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                "❌ You need Administrator permission to delete a tracked stockpile.", ephemeral=True,
            )
            return
        try:
            row = await perform_stockpile_removal(self.stockpile_id, interaction.user.id, str(interaction.user))
        except Exception as e:
            print(f"[stockpile] delete failed for #{self.stockpile_id}: {e}")
            await send_ephemeral(interaction, "⚠️ Something went wrong deleting this stockpile.")
            return
        if not row:
            await interaction.response.send_message("This stockpile was already removed.", ephemeral=True)
            return
        await interaction.response.edit_message(embed=build_removed_embed(row["name"]), view=None)


class StockpileSelect(discord.ui.Select):
    def __init__(self, rows: list[dict], purpose: str):
        options = [
            discord.SelectOption(
                label=r["name"][:100],
                value=str(r["id"]),
                description=f"Stockpile #{r['id']} · {STOCKPILE_STATUS_EMOJI.get(r['status'], '⚪')} {r['status']}",
            )
            for r in rows[:25]  # Discord's limit for select menus
        ]
        super().__init__(placeholder="Choose a stockpile…", options=options)
        self.purpose = purpose

    async def callback(self, interaction: discord.Interaction):
        stockpile_id = int(self.values[0])

        if self.purpose == "history":
            logs = await get_history(stockpile_id)
            if not logs:
                await interaction.response.edit_message(content="No history yet for this stockpile.", view=None)
                return
            lines = [
                f"`{log['action']}` — **{log['actor_name']}** · <t:{int(log['at'].timestamp())}:f>"
                for log in logs
            ]
            await interaction.response.edit_message(content="\n".join(lines), view=None)

        elif self.purpose == "remove":
            row = await perform_stockpile_removal(stockpile_id, interaction.user.id, str(interaction.user))
            if row:
                await edit_stockpile_message(row, embed=build_removed_embed(row["name"]), view=None)
            name = row["name"] if row else "stockpile"
            await interaction.response.edit_message(content=f"🗑️ Stopped tracking **{name}**.", view=None)


class StockpileSelectView(discord.ui.View):
    def __init__(self, rows: list[dict], purpose: str):
        super().__init__(timeout=60)
        self.add_item(StockpileSelect(rows, purpose))


# ── Stockpile timers: slash commands ────────────────────────────────────────────
stockpile_group = app_commands.Group(
    name="stockpile", description="Track private stockpile refresh timers", guild_only=True,
)
stockpile_admin = app_commands.checks.has_permissions(administrator=True)


@stockpile_group.command(name="create", description="Start tracking a new stockpile timer")
@app_commands.describe(
    name="Name for the stockpile (e.g. 'Bridgehead A depot')",
    location="Where it is in-game (map hex / coordinates)",
    access_code="The in-game access code for this stockpile",
    hours="Hours until it expires if not reset (default 48)",
    warn_hours="Hours remaining at which to start warning (default 6)",
    warn_repeat_minutes="Repeat the warning every N minutes while low (optional; default: warn once)",
    role="Role to ping for warnings (optional; falls back to the server default)",
)
@officer_only()
async def stockpile_create_cmd(
    interaction: discord.Interaction,
    name: app_commands.Range[str, 1, 100],
    location: app_commands.Range[str, 1, 200],
    access_code: app_commands.Range[str, 1, 100],
    hours: app_commands.Range[float, 0.1, 720.0] = 48.0,
    warn_hours: app_commands.Range[float, 0.1, 720.0] = 6.0,
    warn_repeat_minutes: app_commands.Range[int, 5, 1440] = None,
    role: discord.Role = None,
):
    if not await ensure_db_available(interaction):
        return

    # The post (and its access code) always goes to the configured stockpile channel,
    # regardless of where this command was run — that channel's permissions are what
    # keeps the access code restricted to the ranks that should see it.
    target_channel_id = (await get_guild_settings(interaction.guild_id)).get("stockpile_channel_id")
    if not target_channel_id:
        await interaction.response.send_message(NO_STOCKPILE_CHANNEL_MSG, ephemeral=True)
        return
    target_channel = interaction.client.get_channel(target_channel_id)
    if target_channel is None:
        await interaction.response.send_message(
            "⚠️ The configured stockpile channel no longer exists. An admin needs to run "
            "`/stockpile set_channel` again.",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True)
    row = await create_stockpile(
        guild_id=interaction.guild_id,
        channel_id=target_channel_id,
        name=name,
        location=location,
        access_code=access_code,
        duration_hours=hours,
        warn_threshold_hours=warn_hours,
        warn_repeat_minutes=warn_repeat_minutes,
        warn_role_id=role.id if role else None,
        actor_id=interaction.user.id,
        actor_name=str(interaction.user),
    )
    view = StockpileResetView(row["id"])
    try:
        msg = await target_channel.send(embed=build_stockpile_embed(row), view=view)
    except discord.HTTPException as e:
        # Don't leave an active stockpile with no post behind (it would still send warnings).
        await remove_stockpile(row["id"])
        if isinstance(e, discord.Forbidden):
            text = missing_post_perms_msg(target_channel) + ", then run `/stockpile create` again."
        else:
            print(f"[stockpile] failed to post stockpile #{row['id']}: {e}")
            text = "⚠️ Discord rejected the stockpile post. Please try again."
        await interaction.followup.send(text, ephemeral=True)
        return
    await set_message_id(row["id"], msg.id)
    bot.add_view(view, message_id=msg.id)
    await interaction.followup.send(f"✅ Now tracking **{name}** in {target_channel.mention}.", ephemeral=True)


@stockpile_group.command(name="list", description="List tracked stockpiles (only usable in the stockpile channel)")
async def stockpile_list_cmd(interaction: discord.Interaction):
    if not await ensure_db_available(interaction) or not await require_stockpile_channel(interaction):
        return
    rows = await list_stockpiles(interaction.guild_id)
    if not rows:
        await interaction.response.send_message(
            "No stockpiles are being tracked yet. Use `/stockpile create`.", ephemeral=True,
        )
        return
    lines = [
        f"{STOCKPILE_STATUS_EMOJI.get(r['status'], '⚪')} **{r['name']}** — 📍 {r['location'] or '—'} · "
        f"🔑 `{r['access_code'] or '—'}` · <t:{int(stockpile_expires_at(r).timestamp())}:R>"
        for r in rows
    ]
    description = "\n".join(lines)
    if len(description) > 4096:  # embed description limit
        description = description[:4000].rsplit("\n", 1)[0] + "\n…and more"
    embed = discord.Embed(title="📦 Tracked Stockpiles", description=description, color=discord.Color.blurple())
    await interaction.response.send_message(embed=embed, ephemeral=True)


@stockpile_group.command(name="history", description="View recent reset history for a stockpile (only usable in the stockpile channel)")
async def stockpile_history_cmd(interaction: discord.Interaction):
    if not await ensure_db_available(interaction) or not await require_stockpile_channel(interaction):
        return
    rows = await list_stockpiles(interaction.guild_id)
    if not rows:
        await interaction.response.send_message("No stockpiles tracked yet.", ephemeral=True)
        return
    await interaction.response.send_message(
        "Pick a stockpile:", view=StockpileSelectView(rows, "history"), ephemeral=True,
    )


@stockpile_group.command(name="remove", description="[Admin] Stop tracking a stockpile (only usable in the stockpile channel)")
@stockpile_admin
async def stockpile_remove_cmd(interaction: discord.Interaction):
    if not await ensure_db_available(interaction) or not await require_stockpile_channel(interaction):
        return
    rows = await list_stockpiles(interaction.guild_id)
    if not rows:
        await interaction.response.send_message("No stockpiles tracked yet.", ephemeral=True)
        return
    await interaction.response.send_message(
        "Pick a stockpile to remove:", view=StockpileSelectView(rows, "remove"), ephemeral=True,
    )


@stockpile_group.command(name="set_default_role", description="[Admin] Set the default role pinged for stockpile warnings")
@app_commands.describe(role="The role to ping when a stockpile needs attention")
@stockpile_admin
async def stockpile_set_default_role_cmd(interaction: discord.Interaction, role: discord.Role):
    if not await ensure_db_available(interaction):
        return
    await upsert_guild_setting(interaction.guild_id, "default_warn_role_id", role.id)
    await interaction.response.send_message(
        f"✅ {role.mention} will be pinged for stockpile warnings by default.", ephemeral=True,
    )


@stockpile_group.command(name="set_channel", description="[Admin] Set the restricted channel stockpile timers are posted and managed in")
@app_commands.describe(channel="The channel only your stockpile-access ranks can see")
@stockpile_admin
async def stockpile_set_channel_cmd(interaction: discord.Interaction, channel: discord.TextChannel):
    if not await ensure_db_available(interaction):
        return
    await upsert_guild_setting(interaction.guild_id, "stockpile_channel_id", channel.id)
    await interaction.response.send_message(
        f"✅ Stockpile timers will now be posted in {channel.mention}. "
        f"`/stockpile list`, `/stockpile history`, and `/stockpile remove` can only be used there.",
        ephemeral=True,
    )


tree.add_command(stockpile_group)


# ── Stockpile timers: background watcher ────────────────────────────────────────
def compute_watch(row: dict, now: datetime) -> tuple[str, bool, datetime]:
    """Returns (new_status, should_warn, expires_at) for a stockpile row."""
    expires_at = stockpile_expires_at(row)
    remaining_seconds = (expires_at - now).total_seconds()

    if remaining_seconds <= 0:
        new_status = "expired"
    elif remaining_seconds <= row["warn_threshold_hours"] * 3600:
        new_status = "warning"
    else:
        new_status = "ok"

    should_warn = False
    if new_status in ("warning", "expired"):
        if row["last_warned_at"] is None:
            should_warn = True
        elif new_status == "expired" and row["status"] != "expired":
            # Always send the EXPIRED alert once, even if a low-time warning already went out.
            should_warn = True
        elif row["warn_repeat_minutes"] and row["warn_repeat_minutes"] > 0:
            elapsed_minutes = (now - row["last_warned_at"]).total_seconds() / 60
            if elapsed_minutes >= row["warn_repeat_minutes"]:
                should_warn = True
    return new_status, should_warn, expires_at


async def process_stockpile(row: dict, now: datetime, default_roles: dict[int, int | None]):
    new_status, should_warn, expires_at = compute_watch(row, now)

    if new_status != row["status"]:
        await edit_stockpile_message(row, embed=build_stockpile_embed({**row, "status": new_status}))

    if should_warn:
        if row["guild_id"] not in default_roles:
            default_roles[row["guild_id"]] = (await get_guild_settings(row["guild_id"])).get("default_warn_role_id")
        role_id = row["warn_role_id"] or default_roles[row["guild_id"]]
        unix = int(expires_at.timestamp())
        if new_status == "expired":
            body = f"🔴 **{row['name']}** stockpile timer has EXPIRED (was due <t:{unix}:R>) — it may already be gone!"
        else:
            body = f"🟡 **{row['name']}** stockpile timer expires <t:{unix}:R> — someone needs to refresh it in-game."
        if role_id:
            text = f"<@&{role_id}> {body}"
            # Only the configured warning role may ping — never anything inside the stockpile name.
            allowed = discord.AllowedMentions(everyone=False, users=False, roles=[discord.Object(role_id)])
        else:
            text = body + "\n*(No warning role configured — an admin can run `/stockpile set_default_role`.)*"
            allowed = discord.AllowedMentions.none()
        try:
            await bot.get_partial_messageable(row["channel_id"]).send(text, allowed_mentions=allowed)
        except (discord.NotFound, discord.Forbidden):
            pass

    if new_status != row["status"] or should_warn:
        await update_watch_state(row["id"], new_status, warned=should_warn)


@tasks.loop(minutes=3)
async def check_stockpiles():
    # An unhandled exception permanently stops a tasks.loop, so nothing may escape here.
    try:
        rows = await list_all_active_stockpiles()
    except Exception as e:
        print(f"[stockpile] failed to fetch stockpiles: {e}")
        return

    now = datetime.now(timezone.utc)
    default_roles: dict[int, int | None] = {}
    for row in rows:
        try:
            await process_stockpile(row, now, default_roles)
        except Exception:
            print(f"[stockpile] failed to process stockpile #{row.get('id')}:")
            traceback.print_exc()


@check_stockpiles.before_loop
async def before_check_stockpiles():
    await bot.wait_until_ready()


# ── Run ───────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    TOKEN = os.environ.get("DISCORD_TOKEN")
    if not TOKEN:
        raise ValueError("Set the DISCORD_TOKEN environment variable.")
    bot.run(TOKEN)
