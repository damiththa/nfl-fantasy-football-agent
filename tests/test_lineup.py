from datetime import datetime, timezone

from src.analysis.lineup import get_player_matchup_info, optimize_lineup
from src.config import CHIPS_AHOY, PNA_2026
from src.data.vegas import GameOdds
from src.espn.matchup import MatchupData
from src.espn.roster import ParsedRoster, RosterPlayer
from src.intelligence.gemini_client import GeminiIntelligenceClient


def _create_mock_roster(num_rb: int = 4, num_wr: int = 5, injured_rb: bool = False) -> ParsedRoster:
    players = [
        RosterPlayer("Patrick Mahomes", "QB", "KC", "QB", 22.0, 0.0, "NORMAL", 10, 99.0),
        RosterPlayer("Travis Kelce", "TE", "KC", "TE", 14.0, 0.0, "NORMAL", 10, 98.0),
        RosterPlayer("SF Defense", "DST", "SF", "D/ST", 8.0, 0.0, "NORMAL", 9, 90.0),
        RosterPlayer("Harrison Butker", "K", "KC", "K", 9.0, 0.0, "NORMAL", 10, 85.0),
    ]

    for i in range(num_rb):
        status = "OUT" if injured_rb and i == 0 else "NORMAL"
        proj = 18.0 - (i * 3.0)
        players.append(RosterPlayer(f"RB_{i}", "RB", "SF", "RB", proj, 0.0, status, 9, 80.0))

    for i in range(num_wr):
        proj = 17.0 - (i * 2.5)
        players.append(RosterPlayer(f"WR_{i}", "WR", "DAL", "WR", proj, 0.0, "NORMAL", 7, 85.0))

    return ParsedRoster(team_name="Mad Dawg Team", players=players)


def test_game_theory_strategies():
    roster = _create_mock_roster()

    # Heavy Favorite (+15 margin)
    matchup_fav = MatchupData(
        week=1,
        your_team=roster,
        opponent_team=None,
        your_projected=135.0,
        opp_projected=115.0,
        projected_margin=20.0,
        is_favorite=True,
    )
    rec_fav = optimize_lineup(PNA_2026, 1, roster, matchup_fav)
    assert rec_fav.game_theory_strategy == "PROTECT_LEAD"

    # Heavy Underdog (-18 margin)
    matchup_dog = MatchupData(
        week=1,
        your_team=roster,
        opponent_team=None,
        your_projected=100.0,
        opp_projected=125.0,
        projected_margin=-25.0,
        is_favorite=False,
    )
    rec_dog = optimize_lineup(PNA_2026, 1, roster, matchup_dog)
    assert rec_dog.game_theory_strategy == "SEEK_VARIANCE"

    # Close contest (+3 margin)
    matchup_close = MatchupData(
        week=1,
        your_team=roster,
        opponent_team=None,
        your_projected=118.0,
        opp_projected=115.0,
        projected_margin=3.0,
        is_favorite=True,
    )
    rec_close = optimize_lineup(PNA_2026, 1, roster, matchup_close)
    assert rec_close.game_theory_strategy == "BALANCED"


def test_lineup_respects_roster_slots_pna_vs_chips():
    roster = _create_mock_roster()

    # PNA 2026 has 2 FLEX slots and NO Kicker (total starters = 9: 1 QB, 2 RB, 2 WR, 1 TE, 2 FLEX, 1 DST)
    rec_pna = optimize_lineup(PNA_2026, 1, roster)
    starters_pna = rec_pna.recommended_starters
    assert len(starters_pna) == PNA_2026.roster.total_starters
    assert not any(p.position == "K" for p in starters_pna)

    # Chips Ahoy has 1 FLEX slot and 1 Kicker (total starters = 9: 1 QB, 2 RB, 2 WR, 1 TE, 1 FLEX, 1 DST, 1 K)
    rec_chips = optimize_lineup(CHIPS_AHOY, 1, roster)
    starters_chips = rec_chips.recommended_starters
    assert len(starters_chips) == CHIPS_AHOY.roster.total_starters
    assert any(p.position == "K" for p in starters_chips)


def test_starter_ordering_pna_and_chips():
    roster = _create_mock_roster()

    # PNA 2026: QB, RB, RB, WR, WR, TE, FLEX, FLEX, D/ST (D/ST is strictly last)
    rec_pna = optimize_lineup(PNA_2026, 1, roster)
    pna_positions = [p.position for p in rec_pna.recommended_starters]
    assert pna_positions == ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "FLEX", "D/ST"]
    assert pna_positions[-1] == "D/ST"

    # Chips Ahoy: QB, RB, RB, WR, WR, TE, FLEX, K, D/ST (D/ST is strictly last)
    rec_chips = optimize_lineup(CHIPS_AHOY, 1, roster)
    chips_positions = [p.position for p in rec_chips.recommended_starters]
    assert chips_positions == ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "K", "D/ST"]
    assert chips_positions[-1] == "D/ST"


def test_vacant_slots_and_actionable_swaps():
    # Roster where starters are on bench and slots are vacant
    players = [
        RosterPlayer("Patrick Mahomes", "QB", "KC", "Bench", 22.0, 0.0, "NORMAL", 10, 99.0),
        RosterPlayer("Travis Kelce", "TE", "KC", "Bench", 14.0, 0.0, "NORMAL", 10, 98.0),
        RosterPlayer("SF Defense", "DST", "SF", "Bench", 8.0, 0.0, "NORMAL", 9, 90.0),
        RosterPlayer("RB_0", "RB", "SF", "Bench", 18.0, 0.0, "NORMAL", 9, 80.0),
        RosterPlayer("RB_1", "RB", "SF", "Bench", 15.0, 0.0, "NORMAL", 9, 80.0),
        RosterPlayer("WR_0", "WR", "DAL", "Bench", 17.0, 0.0, "NORMAL", 7, 85.0),
        RosterPlayer("WR_1", "WR", "DAL", "Bench", 14.5, 0.0, "NORMAL", 7, 85.0),
        RosterPlayer("WR_2", "WR", "DAL", "Bench", 12.0, 0.0, "NORMAL", 7, 85.0),
        RosterPlayer("WR_3", "WR", "DAL", "Bench", 9.5, 0.0, "NORMAL", 7, 85.0),
        # Bad starter who is injured in starting slot
        RosterPlayer("Injured Guy", "RB", "NYJ", "RB", 2.0, 0.0, "OUT", 5, 10.0),
    ]
    roster = ParsedRoster(team_name="Mad Dawg Team", players=players, starters=[players[-1]], bench=players[:-1])

    rec = optimize_lineup(PNA_2026, 1, roster)

    # Vacant slots must be detected
    assert len(rec.vacant_slots) > 0
    # Suboptimal starter (Injured Guy) must be flagged
    assert any("Injured Guy" in s for s in rec.suboptimal_starters)
    # Actionable swaps must be populated
    assert len(rec.actionable_swaps) > 0
    # Current slot of starters should reflect ESPN
    mahomes_rec = next(s for s in rec.recommended_starters if s.player_name == "Patrick Mahomes")
    assert mahomes_rec.current_slot == "Bench"
    assert mahomes_rec.alignment == "SWAP_TO_START"


def test_current_lineup_and_current_bench_directives():
    # Roster with active starters, an injured starter, and bench players
    mahomes = RosterPlayer("Patrick Mahomes", "QB", "KC", "QB", 22.0, 0.0, "NORMAL", 10, 99.0)
    kelce = RosterPlayer("Travis Kelce", "TE", "KC", "TE", 14.0, 0.0, "NORMAL", 10, 98.0)
    wr1 = RosterPlayer("WR_1", "WR", "DAL", "WR", 16.0, 0.0, "NORMAL", 7, 90.0)
    wr2 = RosterPlayer("WR_2", "WR", "DAL", "WR", 14.0, 0.0, "NORMAL", 7, 85.0)
    wr3 = RosterPlayer("WR_3", "WR", "DAL", "WR", 12.0, 0.0, "NORMAL", 7, 80.0)
    wr4 = RosterPlayer("WR_4", "WR", "DAL", "WR", 11.0, 0.0, "NORMAL", 7, 75.0)
    rb1 = RosterPlayer("RB_1", "RB", "SF", "RB", 15.0, 0.0, "NORMAL", 9, 85.0)
    injured = RosterPlayer("Injured Guy", "RB", "NYJ", "RB", 2.0, 0.0, "OUT", 5, 10.0)
    dst = RosterPlayer("SF Defense", "DST", "SF", "D/ST", 8.0, 0.0, "NORMAL", 9, 90.0)

    rb_bench = RosterPlayer("RB_Bench", "RB", "SF", "BE", 18.0, 0.0, "NORMAL", 9, 88.0)
    deep_bench = RosterPlayer("Deep Bench WR", "WR", "DAL", "BE", 3.0, 0.0, "NORMAL", 7, 20.0)

    players = [mahomes, kelce, wr1, wr2, wr3, wr4, rb1, injured, dst, rb_bench, deep_bench]
    roster = ParsedRoster(
        team_name="Mad Dawg Team",
        players=players,
        starters=[mahomes, kelce, wr1, wr2, wr3, wr4, rb1, injured, dst],
        bench=[rb_bench, deep_bench],
    )

    rec = optimize_lineup(PNA_2026, 1, roster)

    # Verify current_lineup exists and has correct directives
    assert len(rec.current_lineup) == 9
    assert rec.current_lineup[-1].position == "D/ST"
    lineup_dict = {p.player_name: p for p in rec.current_lineup}

    # Mahomes is an optimal starter -> KEEP_STARTING
    assert lineup_dict["Patrick Mahomes"].action == "KEEP_STARTING"
    assert "KEEP STARTING" in lineup_dict["Patrick Mahomes"].action_label

    # Kelce is an optimal starter -> KEEP_STARTING
    assert lineup_dict["Travis Kelce"].action == "KEEP_STARTING"

    # Injured Guy is suboptimal / OUT -> BENCH_NOW
    assert lineup_dict["Injured Guy"].action == "BENCH_NOW"
    assert "BENCH THIS PLAYER" in lineup_dict["Injured Guy"].action_label

    # Verify current_bench exists and has correct directives
    assert len(rec.current_bench) == 2
    bench_dict = {p.player_name: p for p in rec.current_bench}

    # RB_Bench has 18.0 pts, is optimal -> PROMOTE_TO_START
    assert bench_dict["RB_Bench"].action == "PROMOTE_TO_START"
    assert "START THIS PLAYER" in bench_dict["RB_Bench"].action_label

    # Deep Bench WR has 3.0 pts, is backup depth -> STAY_ON_BENCH
    assert bench_dict["Deep Bench WR"].action == "STAY_ON_BENCH"
    assert "KEEP ON BENCH" in bench_dict["Deep Bench WR"].action_label



def test_benches_injured_players():
    # RB_0 is marked OUT
    roster = _create_mock_roster(injured_rb=True)
    rec = optimize_lineup(PNA_2026, 1, roster)

    # RB_0 must not be in starters
    starter_names = {p.player_name for p in rec.recommended_starters}
    assert "RB_0" not in starter_names

    # RB_0 should be in bench
    bench_names = {p.player_name for p in rec.bench_players}
    assert "RB_0" in bench_names


def test_optimize_lineup_with_gemini_client():
    roster = _create_mock_roster()

    class MockModels:
        def generate_content(self, *args, **kwargs):
            class Response:
                text = (
                    '{"league_id": 991059191, "week": 1, "game_theory_strategy": "BALANCED", '
                    '"strategy_reasoning": "Tight projected matchup", '
                    '"recommended_starters": [{"player_name": "Patrick Mahomes", "position": "QB", "team": "KC", "action": "START", "confidence": 0.9, "floor": 18.0, "ceiling": 30.0, "projected_points": 22.0, "reasoning": "Elite QB"}], '
                    '"bench_players": [], "key_flex_decisions": []}'
                )

            return Response()

    class MockSdk:
        models = MockModels()

    client = GeminiIntelligenceClient(mock_client=MockSdk())
    rec = optimize_lineup(PNA_2026, 1, roster, client=client)
    assert rec.league_id == 991059191
    assert rec.recommended_starters[0].player_name == "Patrick Mahomes"


def test_get_player_matchup_info():
    # 2026-09-13 20:25 UTC = Sun 4:25 PM EDT
    kickoff = datetime(2026, 9, 13, 20, 25, tzinfo=timezone.utc)
    odds = [
        GameOdds(
            game_id="401671789",
            home_team="KC",
            away_team="BAL",
            spread=-3.0,
            over_under=46.5,
            home_implied_total=24.8,
            away_implied_total=21.8,
            game_time=kickoff,
            status="pre",
        )
    ]

    # Home team
    opp, ha, m_disp, g_time = get_player_matchup_info("KC", odds, bye_week=10, current_week=1)
    assert opp == "BAL"
    assert ha == "HOME"
    assert m_disp == "vs. BAL"
    assert g_time == "Sun 4:25 PM ET"

    # Away team
    opp, ha, m_disp, g_time = get_player_matchup_info("BAL", odds, bye_week=10, current_week=1)
    assert opp == "KC"
    assert ha == "AWAY"
    assert m_disp == "@ KC"
    assert g_time == "Sun 4:25 PM ET"

    # Bye week
    opp, ha, m_disp, g_time = get_player_matchup_info("SF", odds, bye_week=9, current_week=9)
    assert opp is None
    assert ha is None
    assert m_disp == "BYE"
    assert g_time == "Bye Week"

    # Unknown / Free agent
    opp, ha, m_disp, g_time = get_player_matchup_info("FA", odds)
    assert opp is None
    assert ha is None
    assert m_disp is None
    assert g_time is None


def test_player_cards_include_matchup_and_game_time():
    mahomes = RosterPlayer("Patrick Mahomes", "QB", "KC", "QB", 22.0, 0.0, "NORMAL", 10, 99.0)
    kelce = RosterPlayer("Travis Kelce", "TE", "KC", "TE", 14.0, 0.0, "NORMAL", 10, 98.0)
    rb_sf = RosterPlayer("Christian McCaffrey", "RB", "SF", "RB", 19.0, 0.0, "NORMAL", 9, 99.0)
    wr_dal = RosterPlayer("CeeDee Lamb", "WR", "DAL", "WR", 18.0, 0.0, "NORMAL", 7, 98.0)
    dst_sf = RosterPlayer("SF Defense", "DST", "SF", "D/ST", 8.0, 0.0, "NORMAL", 9, 90.0)
    bench_rb = RosterPlayer("Jordan Mason", "RB", "SF", "BE", 11.0, 0.0, "NORMAL", 9, 70.0)

    players = [mahomes, kelce, rb_sf, wr_dal, dst_sf, bench_rb]
    roster = ParsedRoster(
        team_name="Mad Dawg Team",
        players=players,
        starters=[mahomes, kelce, rb_sf, wr_dal, dst_sf],
        bench=[bench_rb],
    )

    kickoff_kc = datetime(2026, 9, 13, 20, 25, tzinfo=timezone.utc)  # Sun 4:25 PM ET
    kickoff_sf = datetime(2026, 9, 13, 17, 0, tzinfo=timezone.utc)   # Sun 1:00 PM ET

    odds = [
        GameOdds(
            game_id="401671789",
            home_team="KC",
            away_team="BAL",
            spread=-3.0,
            over_under=46.5,
            home_implied_total=24.8,
            away_implied_total=21.8,
            game_time=kickoff_kc,
            status="pre",
        ),
        GameOdds(
            game_id="401671790",
            home_team="SF",
            away_team="LAR",
            spread=-4.5,
            over_under=44.0,
            home_implied_total=24.2,
            away_implied_total=19.8,
            game_time=kickoff_sf,
            status="pre",
        ),
    ]

    rec = optimize_lineup(PNA_2026, 1, roster, odds=odds)

    # Starters on current_lineup
    mahomes_card = next(p for p in rec.current_lineup if p.player_name == "Patrick Mahomes")
    assert mahomes_card.opponent == "BAL"
    assert mahomes_card.home_away == "HOME"
    assert mahomes_card.matchup_display == "vs. BAL"
    assert mahomes_card.game_time == "Sun 4:25 PM ET"

    # Recommended starters
    mahomes_starter = next(s for s in rec.recommended_starters if s.player_name == "Patrick Mahomes")
    assert mahomes_starter.opponent == "BAL"
    assert mahomes_starter.home_away == "HOME"
    assert mahomes_starter.matchup_display == "vs. BAL"
    assert mahomes_starter.game_time == "Sun 4:25 PM ET"

    # Bench players
    bench_sf = [p for p in rec.current_bench if p.team == "SF"]
    if bench_sf:
        p = bench_sf[0]
        assert p.opponent == "LAR"
        assert p.home_away == "HOME"
        assert p.matchup_display == "vs. LAR"
        assert p.game_time == "Sun 1:00 PM ET"


def test_optimize_lineup_injects_stats_and_dvp_into_gemini(monkeypatch):
    from src.data.stats import PlayerStats

    roster = _create_mock_roster(num_rb=2, num_wr=2)
    # Set opponent and DvP on Patrick Mahomes
    roster.players[0].pro_opponent = "LV"
    roster.players[0].opponent_pos_rank = 30  # Easy matchup

    mock_ps = {
        "Patrick Mahomes": PlayerStats(
            player_name="Patrick Mahomes",
            player_id="1",
            team="KC",
            position="QB",
            snap_pct=99.2,
            target_share=0.0,
            wopr=0.0,
            red_zone_carries=2,
            red_zone_targets=0,
        )
    }
    monkeypatch.setattr("src.analysis.lineup.fetch_player_stats", lambda season: mock_ps)
    monkeypatch.setattr("src.analysis.lineup.fetch_snap_counts", lambda season: mock_ps)

    captured_prompts = []

    class MockModels:
        def generate_content(self, *args, **kwargs):
            class Response:
                text = (
                    '{"league_id": 991059191, "week": 1, "game_theory_strategy": "BALANCED", '
                    '"recommended_starters": [], "bench_players": []}'
                )

            return Response()

    class MockSdk:
        models = MockModels()

    client = GeminiIntelligenceClient(mock_client=MockSdk())

    def mock_format_prompt(*args, **kwargs):
        captured_prompts.append(kwargs)
        return "mock prompt"

    monkeypatch.setattr("src.analysis.lineup.format_lineup_prompt", mock_format_prompt)

    optimize_lineup(PNA_2026, 1, roster, client=client)

    assert len(captured_prompts) == 1
    your_roster_data = captured_prompts[0]["your_roster"]["players"]
    mahomes_data = next(p for p in your_roster_data if p["name"] == "Patrick Mahomes")
    assert mahomes_data["opponent"] == "LV"
    assert "30/32" in mahomes_data["opponent_defense_rank"]
    assert "99.2%" in mahomes_data["snap_pct"]
    assert mahomes_data["red_zone_opps"] == 2


def test_optimize_lineup_uses_slim_ai_response_schema():
    """Verify optimize_lineup requests compact LineupAIResponse and hydrates full enriched LineupRecommendation."""
    from unittest.mock import MagicMock

    from src.intelligence.schemas import (
        LineupAIResponse,
        LineupRecommendation,
        SlimStartSitDecision,
    )

    base_roster = _create_mock_roster(num_rb=2, num_wr=3)
    roster = ParsedRoster(
        team_name=base_roster.team_name,
        players=base_roster.players,
        starters=[p for p in base_roster.players if p.name != "WR_2"],
        bench=[p for p in base_roster.players if p.name == "WR_2"],
    )
    slim_payload = LineupAIResponse(
        game_theory_strategy="BALANCED",
        strategy_reasoning="Balanced approach",
        opponent_matchup_breakdown="Strong matchup at QB and WR.",
        recommended_starters=[
            SlimStartSitDecision(
                player_name="Patrick Mahomes",
                position="QB",
                team="KC",
                action="START",
                confidence=0.95,
                floor=18.0,
                ceiling=28.0,
                projected_points=22.0,
                reasoning="Elite home favorite QB.",
            )
        ],
        bench_players=[
            SlimStartSitDecision(
                player_name="WR_2",
                position="WR",
                team="DAL",
                action="BENCH",
                confidence=0.80,
                floor=6.0,
                ceiling=14.0,
                projected_points=9.5,
                reasoning="Out-projected in flex.",
            )
        ],
        key_flex_decisions=["Start WR_0/WR_1 over WR_2"],
    )

    mock_client = MagicMock()
    mock_client.model = "gemini-4-argon"
    mock_client.generate_structured.return_value = slim_payload

    rec = optimize_lineup(PNA_2026, 1, roster, client=mock_client)
    assert isinstance(rec, LineupRecommendation)
    assert rec.intelligence_backend == "gemini-4-argon"
    assert len(rec.current_lineup) > 0
    assert len(rec.current_bench) > 0
    assert mock_client.generate_structured.call_args.kwargs["response_schema"] is LineupAIResponse


def test_actionable_swaps_and_cards_preserve_reasoning():
    """Verify actionable_swaps include 'Why:', normalized names keep reasoning, and bench cards carry game_script_note."""
    from src.analysis.lineup import enrich_lineup_recommendation_with_espn_status
    from src.intelligence.schemas import LineupRecommendation, StartSitDecision

    starter_out = RosterPlayer("Kenneth Walker III", "RB", "SEA", "RB", 15.0, 0.0, "NORMAL", 10, 95.0)
    starter_suboptimal = RosterPlayer("Suboptimal WR", "WR", "NYJ", "WR", 7.0, 0.0, "NORMAL", 10, 40.0)
    bench_promote = RosterPlayer("DeVonta Smith", "WR", "PHI", "Bench", 17.5, 0.0, "NORMAL", 10, 98.0)
    bench_hold = RosterPlayer("Bench RB", "RB", "LV", "Bench", 6.2, 0.0, "NORMAL", 10, 25.0)
    roster = ParsedRoster(
        team_name="Mad Dawg",
        players=[starter_out, starter_suboptimal, bench_promote, bench_hold],
        starters=[starter_out, starter_suboptimal],
        bench=[bench_promote, bench_hold],
    )

    rec = LineupRecommendation(
        league_id=PNA_2026.league_id,
        week=14,
        game_theory_strategy="BALANCED",
        strategy_reasoning="Maximize PPR targets.",
        recommended_starters=[
            StartSitDecision(
                # Without 'III' suffix to test normalized name fallback
                player_name="Kenneth Walker",
                position="RB",
                team="SEA",
                action="START",
                confidence=0.92,
                floor=12.0,
                ceiling=24.0,
                projected_points=15.0,
                reasoning="Workhorse red-zone share with 26.5 implied team total.",
                game_script_note="Vegas 49.5 O/U",
            ),
            StartSitDecision(
                player_name="DeVonta Smith",
                position="WR",
                team="PHI",
                action="START",
                confidence=0.96,
                floor=13.5,
                ceiling=26.0,
                projected_points=17.5,
                reasoning="Massive 37.7% target share indoors against bottom-5 secondary. Lock him in.",
                game_script_note="Dome shootout",
            ),
        ],
        bench_players=[
            StartSitDecision(
                player_name="Suboptimal WR",
                position="WR",
                team="NYJ",
                action="BENCH",
                confidence=0.85,
                floor=4.0,
                ceiling=11.0,
                projected_points=7.0,
                reasoning="Low 16.0 implied team total on road.",
            ),
            StartSitDecision(
                player_name="Bench RB",
                position="RB",
                team="LV",
                action="BENCH",
                confidence=0.90,
                floor=3.5,
                ceiling=10.5,
                projected_points=6.2,
                reasoning="Rotational backup with 25% snap share.",
                game_script_note="Negative game script risk",
            ),
        ],
    )

    enriched = enrich_lineup_recommendation_with_espn_status(rec, roster, PNA_2026, current_week=14)
    assert len(enriched.actionable_swaps) == 1
    assert "Why: Massive 37.7% target share indoors" in enriched.actionable_swaps[0]

    walker_card = next(p for p in enriched.current_lineup if p.player_name == "Kenneth Walker III")
    assert "Workhorse red-zone share" in walker_card.action_detail

    bench_rb_card = next(p for p in enriched.current_bench if p.player_name == "Bench RB")
    assert bench_rb_card.game_script_note == "Negative game script risk"
    assert bench_rb_card.floor == 3.5
    assert bench_rb_card.ceiling == 10.5

