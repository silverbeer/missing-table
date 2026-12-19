"""What the My Club page shows (SB-2222): a club's teams, and one team's squad.

Pure functions over rows the DAOs read, so the rules are tested without a
database.

A club can hold several teams, in different leagues: IFA has one Homegrown team
and two Academy teams. A team is registered per age group and conference
(``team_mappings``), and the conference names the league. Flex is a child of
Homegrown (``parent_league_id``), so a Flex registration is a Homegrown team's,
never a league of its own here.
"""

from collections import Counter

from dao.side_age_groups import effective_side_age_groups


def _top_league(league: dict | None, by_id: dict[int, dict]) -> dict | None:
    """The league a registration belongs to: its parent when it has one."""
    if not league:
        return None
    return by_id.get(league.get("parent_league_id")) or by_id.get(league["id"]) or league


def _age_number(name: str) -> int:
    digits = "".join(c for c in name if c.isdigit())
    return int(digits) if digits else 99


def _team_option(
    team: dict,
    leagues: dict[int, dict],
    age_groups: dict[int, str],
    played: set[int],
    squad_sizes: dict[int, int],
) -> dict:
    """One team button: its league, and the age groups it can be opened at."""
    found: dict[int, dict] = {}
    conferences: dict[int, list[str]] = {}
    for mapping in team.get("team_mappings") or []:
        age = mapping.get("age_group_id")
        if age is None:
            continue
        conferences.setdefault(age, [])
        division = mapping.get("divisions")
        if not division:
            continue
        own = leagues.get(division.get("league_id"))
        top = _top_league(own, leagues)
        if top:
            found[top["id"]] = top
        # A Flex conference is a second table for the same team. The header
        # names the league conference only.
        is_child = bool(own and own.get("parent_league_id"))
        if not is_child and division["name"] not in conferences[age]:
            conferences[age].append(division["name"])

    if not found:
        home = _top_league(leagues.get(team.get("league_id")), leagues)
        if home:
            found[home["id"]] = home

    # Tournament-only teams have matches and no registration at all.
    ages = [a for a in set(conferences) | played if a in age_groups]
    league = min(found.values(), key=_league_order) if found else None
    return {
        "id": team["id"],
        "name": team["name"],
        "league": league["name"] if league else None,
        "homegrown": any(x["name"] == "Homegrown" for x in found.values()),
        "active": any(x.get("is_active", True) for x in found.values()) if found else True,
        "order": _league_order(league) if league else (999, ""),
        "age_groups": [
            {
                "id": a,
                "name": age_groups[a],
                "conferences": sorted(conferences.get(a, [])),
                "squad_size": squad_sizes.get(a, 0),
            }
            for a in sorted(ages, key=lambda a: _age_number(age_groups[a]))
        ],
    }


def _league_order(league: dict) -> tuple[int, str]:
    # An unordered league (futsal) sorts after every ordered one.
    order = league.get("display_order")
    inactive = 0 if league.get("is_active", True) else 500
    return (inactive + (order if order is not None else 400), league["name"])


def team_options(
    teams: list[dict],
    leagues: list[dict],
    age_groups: list[dict],
    matches: list[dict],
    squad_rows: list[dict],
) -> list[dict]:
    """The club's team buttons, in league order.

    ``matches`` and ``squad_rows`` are the current season's. Teams that cannot
    be opened at any age group, or that play only in a league that has ended,
    are left out while the club has another team to show.
    """
    league_by_id = {x["id"]: x for x in leagues}
    age_names = {a["id"]: a["name"] for a in age_groups}

    played: dict[int, set[int]] = {}
    for match in matches:
        home_age, away_age = effective_side_age_groups(match)
        played.setdefault(match["home_team_id"], set()).add(home_age)
        played.setdefault(match["away_team_id"], set()).add(away_age)

    sizes: dict[int, dict[int, int]] = {}
    for row in squad_rows:
        team_sizes = sizes.setdefault(row["team_id"], {})
        age = row.get("age_group_id")
        if age is not None:
            team_sizes[age] = team_sizes.get(age, 0) + 1

    options = [
        _team_option(t, league_by_id, age_names, played.get(t["id"], set()), sizes.get(t["id"], {})) for t in teams
    ]
    shown = [o for o in options if o["active"] and o["age_groups"]] or options
    shown.sort(key=lambda o: (o["order"], o["name"]))
    return [{k: v for k, v in o.items() if k not in ("active", "order")} for o in shown]


def short_name(first: str | None, last: str | None) -> str | None:
    """First name and last initial. The only form of a name the page shows."""
    first, last = (first or "").strip(), (last or "").strip()
    if first and last:
        return f"{first} {last[0].upper()}"
    return first or None


# What a player with an account has chosen to show their own club. Listed by
# name so a new profile column is never sent by accident.
_PROFILE_FIELDS = (
    "photo_1_url",
    "photo_2_url",
    "photo_3_url",
    "profile_photo_slot",
    "instagram_handle",
    "snapchat_handle",
    "tiktok_handle",
)


def squad(roster: list[dict], accounts: list[dict]) -> list[dict]:
    """The squad, by shirt number.

    ``roster`` is the team's ``players`` rows; ``accounts`` the players whose
    MT account names this team. A player in both is one entry. One with an
    account and no roster row still belongs (they joined by invite).
    """
    by_user = {a["id"]: a for a in accounts}
    rows = []
    for player in roster:
        user_id = player.get("user_profile_id")
        account = by_user.pop(user_id, None) if user_id else None
        rows.append(
            _squad_entry(
                player_id=player["id"],
                user_id=user_id,
                number=player.get("jersey_number"),
                name=(account or {}).get("display_name")
                or short_name(player.get("first_name"), player.get("last_name")),
                positions=player.get("positions") or (account or {}).get("positions"),
                account=account,
            )
        )
    rows += [
        _squad_entry(
            player_id=None,
            user_id=a["id"],
            number=a.get("player_number"),
            name=a.get("display_name"),
            positions=a.get("positions"),
            account=a,
        )
        for a in by_user.values()
    ]
    return sorted(rows, key=lambda r: (r["number"] is None, r["number"] or 0))


def _squad_entry(player_id, user_id, number, name, positions, account) -> dict:
    return {
        "player_id": player_id,
        "user_id": user_id,
        "number": int(number) if str(number or "").isdigit() else None,
        "name": name,
        "positions": positions or [],
        **{f: (account or {}).get(f) for f in _PROFILE_FIELDS},
    }


def usual_lineup(lineups: list[dict], squad_ids: set[int]) -> dict | None:
    """The lineup a team starts most often, from its saved lineups (SB-2223).

    Only lineups in the formation used most are counted, so a position means
    the same thing in each. Every player gets one position: the pairs with the
    most starts are placed first. A player who has left the squad is skipped.
    None when no lineup has been saved, which is not an empty team.
    """
    saved = [row for row in lineups if row.get("positions")]
    if not saved:
        return None
    used = Counter(row["formation_name"] for row in saved)
    # Level: the one used last.
    latest = {row["formation_name"]: row["match"]["match_date"] for row in sorted(saved, key=_match_date)}
    formation = max(used, key=lambda name: (used[name], latest[name]))

    starts: Counter = Counter()
    last: dict[tuple, str] = {}
    for row in sorted((r for r in saved if r["formation_name"] == formation), key=_match_date):
        for slot in row["positions"]:
            key = (slot.get("position"), slot.get("player_id"))
            if key[0] and key[1] in squad_ids:
                starts[key] += 1
                last[key] = row["match"]["match_date"]

    placed: dict[str, dict] = {}
    taken: set[int] = set()
    for position, player_id in sorted(starts, key=lambda k: (starts[k], last[k], -k[1]), reverse=True):
        if position in placed or player_id in taken:
            continue
        placed[position] = {"position": position, "player_id": player_id, "starts": starts[position, player_id]}
        taken.add(player_id)
    return {"formation": formation, "matches": used[formation], "positions": list(placed.values())}


def _match_date(row: dict) -> str:
    return row["match"]["match_date"]
