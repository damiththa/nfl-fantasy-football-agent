"""
Pydantic schemas for Gemini structured outputs in the NFL Fantasy Football Agent.
These schemas guarantee type-safe, machine-parseable analysis from the LLM.
"""

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class StartSitDecision(BaseModel):
    """Start or sit recommendation for an individual player."""

    player_name: str = Field(description="Full name of the player")
    position: str = Field(description="Player primary position (QB, RB, WR, TE, DST, K)")
    team: str = Field(description="NFL team abbreviation (e.g., KC, SF)")
    action: Literal["START", "BENCH"] = Field(description="Recommended action: START or BENCH")
    confidence: float = Field(
        ge=0.0, le=1.0, description="Confidence score in the recommendation from 0.0 to 1.0"
    )
    floor: float = Field(description="Conservative fantasy point projection under poor game script")
    ceiling: float = Field(
        description="Optimistic fantasy point projection under favorable game script"
    )
    projected_points: float = Field(description="Base projected fantasy points")
    actual_points: Optional[float] = Field(
        default=None, description="Actual fantasy points scored if player has already played"
    )
    has_played: bool = Field(
        default=False, description="Whether the player has already played or is currently playing"
    )
    reasoning: str = Field(
        description="Seasoned veteran expert breakdown making the definitive analytical case for why the player must start or sit, synthesizing Vegas totals, matchups, volume, and game script"
    )
    game_script_note: Optional[str] = Field(
        default=None, description="Note on Vegas total, weather, or matchup context"
    )
    current_slot: str = Field(
        default="Bench",
        description="Where the player is currently placed on ESPN (e.g., QB, RB, WR, Bench, IR)",
    )
    alignment: str = Field(
        default="ALIGNED",
        description="Alignment with ESPN: ALIGNED, SWAP_TO_START, MOVE_TO_BENCH",
    )
    opponent: Optional[str] = Field(
        default=None, description="Opponent team abbreviation (e.g. 'ARI', 'KC')"
    )
    home_away: Optional[str] = Field(
        default=None, description="Home or Away status: 'HOME' or 'AWAY'"
    )
    matchup_display: Optional[str] = Field(
        default=None, description="Formatted matchup string (e.g. 'vs. ARI', '@ KC')"
    )
    game_time: Optional[str] = Field(
        default=None, description="Formatted kickoff date and time in ET (e.g. 'Sun 1:00 PM ET')"
    )


class SlimStartSitDecision(BaseModel):
    """Compact LLM output schema for start/sit reasoning without ESPN metadata fields that are enriched deterministically."""

    player_name: str = Field(description="Full name of the player")
    position: str = Field(description="Player primary position (QB, RB, WR, TE, DST, K)")
    team: str = Field(description="NFL team abbreviation (e.g., KC, SF)")
    action: Literal["START", "BENCH"] = Field(description="Recommended action: START or BENCH")
    confidence: float = Field(
        ge=0.0, le=1.0, description="Confidence score in the recommendation from 0.0 to 1.0"
    )
    floor: float = Field(description="Conservative fantasy point projection under poor game script")
    ceiling: float = Field(
        description="Optimistic fantasy point projection under favorable game script"
    )
    projected_points: float = Field(description="Base projected fantasy points")
    reasoning: str = Field(
        description="Seasoned veteran expert breakdown making the definitive analytical case for why the player must start or sit, synthesizing Vegas totals, matchups, volume, and game script"
    )
    game_script_note: Optional[str] = Field(
        default=None, description="Note on Vegas total, weather, or matchup context"
    )

    def to_start_sit_decision(self) -> StartSitDecision:
        """Convert compact LLM decision into full StartSitDecision for downstream ESPN enrichment."""
        return StartSitDecision(**self.model_dump())


class CurrentRosterPlayer(BaseModel):
    """Player on user's current ESPN roster with explicit, actionable start/bench guidance."""

    player_name: str = Field(description="Player full name")
    position: str = Field(description="Primary position (QB, RB, WR, TE, K, D/ST)")
    team: str = Field(description="NFL team abbreviation")
    current_slot: str = Field(description="Current ESPN slot (e.g. QB, RB, WR, FLEX, BE, IR)")
    projected_points: float = Field(description="Projected fantasy points for the week")
    actual_points: Optional[float] = Field(
        default=None, description="Actual points scored so far this week if game has started/finished"
    )
    has_played: bool = Field(
        default=False, description="Whether the player has already played or is currently playing"
    )
    injury_status: str = Field(default="NORMAL", description="Current injury tag")

    action: Literal["KEEP_STARTING", "BENCH_NOW", "PROMOTE_TO_START", "STAY_ON_BENCH"] = Field(
        description="Explicit directive for this player"
    )
    action_label: str = Field(
        description="Human-friendly badge (e.g. '✅ KEEP STARTING', '🚨 BENCH THIS PLAYER', '⚡ START THIS PLAYER', '⏸️ KEEP ON BENCH')"
    )
    action_detail: str = Field(
        description="Seasoned veteran expert breakdown making the definitive analytical case for why to start or bench this player based on workload, Vegas lines, and game script"
    )
    floor: float = Field(default=0.0, description="Conservative floor projection")
    ceiling: float = Field(default=0.0, description="Optimistic ceiling projection")
    game_script_note: Optional[str] = Field(default=None, description="Game script note")
    opponent: Optional[str] = Field(
        default=None, description="Opponent team abbreviation (e.g. 'ARI', 'KC')"
    )
    home_away: Optional[str] = Field(
        default=None, description="Home or Away status: 'HOME' or 'AWAY'"
    )
    matchup_display: Optional[str] = Field(
        default=None, description="Formatted matchup string (e.g. 'vs. ARI', '@ KC')"
    )
    game_time: Optional[str] = Field(
        default=None, description="Formatted kickoff date and time in ET (e.g. 'Sun 1:00 PM ET')"
    )


class LineupHoleAlert(BaseModel):
    """Urgent alert for a vacant, injured, or bye-week starting slot with 3-tier solutions."""

    slot: str = Field(description="Starting slot affected (e.g. 'TE', 'RB2', 'FLEX', 'K')")
    current_status: str = Field(
        description="Reason for alert (e.g. 'VACANT ON ESPN', 'OUT: Knee injury', 'BYE WEEK (Week 7)', 'SUSPENDED')"
    )
    current_player_name: Optional[str] = Field(
        default=None,
        description="Name of the unplayable starter if slot is not completely vacant",
    )
    bench_recommendation: Optional[str] = Field(
        default=None,
        description="Internal bench fix: Top eligible healthy bench player to promote, or warning if bench is exhausted",
    )
    waiver_recommendation: Optional[str] = Field(
        default=None,
        description="Free agency fix: Top available waiver targets to claim and suggested drop candidate",
    )
    trade_recommendation: Optional[str] = Field(
        default=None,
        description="Trade market fix: Opposing manager with surplus at this position to target",
    )


class LineupRecommendation(BaseModel):
    """Complete starting lineup recommendation tailored to matchup game theory."""

    league_id: int = Field(description="ESPN League ID")
    week: int = Field(description="NFL Week number")
    game_theory_strategy: Literal["PROTECT_LEAD", "SEEK_VARIANCE", "BALANCED"] = Field(
        description="Lineup approach: PROTECT_LEAD (high-floor), SEEK_VARIANCE (high-ceiling underdog), or BALANCED"
    )
    strategy_reasoning: str = Field(description="Why this game-theory approach was selected")
    lineup_hole_alerts: list[LineupHoleAlert] = Field(
        default_factory=list,
        description="Emergency alerts for vacant slots, injuries, or bye weeks with bench, waiver, and trade solutions",
    )
    actual_total_points: Optional[float] = Field(
        default=None, description="Total actual points scored so far by active starters"
    )
    projected_total_points: Optional[float] = Field(
        default=None, description="Total projected points for active starters"
    )
    opponent_name: Optional[str] = Field(
        default=None, description="Name of opposing matchup team"
    )
    opponent_projected_total: Optional[float] = Field(
        default=None, description="Total projected points for opponent starting lineup"
    )
    opponent_actual_total: Optional[float] = Field(
        default=None, description="Total actual points scored so far by opponent starting lineup"
    )
    opponent_matchup_breakdown: Optional[str] = Field(
        default=None,
        description="Seasoned veteran coach breakdown analyzing how this lineup counters the specific opponent roster and exploits matchup edges",
    )
    current_lineup: list[CurrentRosterPlayer] = Field(
        default_factory=list,
        description="User's exact ESPN starting lineup as-is, each with an explicit start/bench verdict",
    )
    current_bench: list[CurrentRosterPlayer] = Field(
        default_factory=list,
        description="User's exact ESPN bench as-is, each with an explicit keep/promote verdict",
    )
    recommended_starters: list[StartSitDecision] = Field(
        description="Recommended starting lineup players"
    )
    bench_players: list[StartSitDecision] = Field(description="Recommended bench players")
    key_flex_decisions: list[str] = Field(
        default_factory=list, description="Key toss-ups and flex selection explanations"
    )
    vacant_slots: list[str] = Field(
        default_factory=list,
        description="Starting slots that are currently empty on ESPN (e.g. TE, K, D/ST)",
    )
    suboptimal_starters: list[str] = Field(
        default_factory=list,
        description="Players currently starting on ESPN who are recommended to be benched",
    )
    actionable_swaps: list[str] = Field(
        default_factory=list,
        description="Explicit player swap instructions to make in ESPN app",
    )
    slate_label: Optional[str] = Field(
        default=None,
        description="Active kickoff slate description and countdown (e.g. '1:00 PM EST Early Slate (in 75m)')",
    )
    imminent_slate: Optional[dict[str, Any]] = Field(
        default=None,
        description="Kickoff-aware slate breakdown, including countdown minutes, locked teams, and imminent games",
    )
    generated_at: str = Field(
        default="",
        description="Date and time when this report was generated (e.g. 'Monday, Sep 7, 2026 at 3:15 PM EDT')",
    )
    intelligence_backend: Optional[str] = Field(
        default=None,
        description="Active AI model identifier or 'deterministic_fallback'",
    )
    fallback_reason: Optional[str] = Field(
        default=None,
        description="Diagnostic error details if deterministic fallback was triggered",
    )


class LineupAIResponse(BaseModel):
    """Focused LLM generation schema for lineup optimization (eliminates ~47% duplicated output tokens overwritten during deterministic ESPN enrichment)."""

    game_theory_strategy: Literal["PROTECT_LEAD", "SEEK_VARIANCE", "BALANCED"] = Field(
        description="Lineup approach: PROTECT_LEAD (high-floor), SEEK_VARIANCE (high-ceiling underdog), or BALANCED"
    )
    strategy_reasoning: str = Field(
        default="", description="Why this game-theory approach was selected"
    )
    opponent_matchup_breakdown: Optional[str] = Field(
        default=None,
        description="Seasoned veteran coach breakdown analyzing how this lineup counters the specific opponent roster and exploits matchup edges",
    )
    recommended_starters: list[SlimStartSitDecision] = Field(
        default_factory=list, description="Recommended starting lineup players"
    )
    bench_players: list[SlimStartSitDecision] = Field(
        default_factory=list, description="Recommended bench players"
    )
    key_flex_decisions: list[str] = Field(
        default_factory=list, description="Key toss-ups and flex selection explanations"
    )

    def to_lineup_recommendation(self, league_id: int, week: int) -> LineupRecommendation:
        """Hydrate a LineupRecommendation skeleton ready for enrich_lineup_recommendation_with_espn_status()."""
        return LineupRecommendation(
            league_id=league_id,
            week=week,
            game_theory_strategy=self.game_theory_strategy,
            strategy_reasoning=self.strategy_reasoning,
            opponent_matchup_breakdown=self.opponent_matchup_breakdown,
            recommended_starters=[s.to_start_sit_decision() for s in self.recommended_starters],
            bench_players=[b.to_start_sit_decision() for b in self.bench_players],
            key_flex_decisions=list(self.key_flex_decisions),
        )


class WaiverRecommendation(BaseModel):
    """Waiver pickup recommendation."""

    player_name: str = Field(description="Player to target on waivers")
    position: str = Field(description="Player position")
    team: str = Field(description="NFL team abbreviation")
    priority: Literal["MUST_ADD", "HIGH", "MEDIUM", "SPECULATIVE"] = Field(
        description="Waiver priority tier"
    )
    recommended_drop: Optional[str] = Field(
        default=None, description="Player on your roster to drop to make room"
    )
    reasoning: str = Field(description="Why this player should be claimed")
    upside_summary: str = Field(
        description="Rest-of-season role potential, injury fill-in, or trend breakout"
    )


class WaiverReport(BaseModel):
    """Full weekly waiver analysis."""

    league_id: int = Field(description="ESPN League ID")
    week: int = Field(description="Current week")
    is_move_recommended: bool = Field(
        default=True,
        description="Whether any waiver moves are actively recommended this week",
    )
    coach_verdict: Literal["STAND_PAT", "EXECUTE_CLAIMS"] = Field(
        default="EXECUTE_CLAIMS",
        description="Head coach verdict: STAND_PAT if no moves are warranted, or EXECUTE_CLAIMS",
    )
    stand_pat_reasoning: Optional[str] = Field(
        default=None,
        description="Detailed coaching reasoning if standing pat is the recommended move",
    )
    targets: list[WaiverRecommendation] = Field(
        default_factory=list,
        description="Ranked waiver targets, empty if standing pat",
    )
    roster_drop_candidates: list[str] = Field(
        default_factory=list,
        description="Players on roster whose opportunity/snap share is declining",
    )
    overall_waiver_strategy: str = Field(
        description="Strategic overview for this week's waiver cycle"
    )
    intelligence_backend: Optional[str] = Field(
        default=None,
        description="Active AI model identifier or 'deterministic_fallback'",
    )
    fallback_reason: Optional[str] = Field(
        default=None,
        description="Diagnostic error details if deterministic fallback was triggered",
    )


class TradeEvaluation(BaseModel):
    """Analysis and verdict on a proposed trade evaluated against the current roster."""

    verdict: Literal["ACCEPT", "REJECT", "COUNTER", "INVALID"] = Field(
        description="Verdict on the trade. Must be INVALID if player ownership checks fail."
    )
    is_valid_trade: bool = Field(
        default=True,
        description="Whether the trade is structurally valid based on roster ownership",
    )
    roster_validation_errors: list[str] = Field(
        default_factory=list,
        description="List of roster ownership errors if invalid (e.g. giving unowned player or receiving already owned player)",
    )
    pre_trade_starting_points: Optional[float] = Field(
        default=None,
        description="Projected optimal weekly starting lineup points before the trade",
    )
    post_trade_starting_points: Optional[float] = Field(
        default=None,
        description="Projected optimal weekly starting lineup points after the trade",
    )
    net_starting_points_change: Optional[float] = Field(
        default=None,
        description="Net weekly starting lineup impact (positive = starting upgrade)",
    )
    starting_lineup_changes: list[str] = Field(
        default_factory=list,
        description="Specific lineup slot changes (who enters, exits, or is benched)",
    )
    positional_depth_impact: Optional[str] = Field(
        default=None,
        description="How the trade alters positional depth and roster construction balance",
    )
    your_vorp_change: float = Field(
        default=0.0,
        description="Estimated net change in Value Over Replacement Player for your roster",
    )
    starting_lineup_impact: str = Field(
        description="How the trade specifically alters your weekly starting lineup quality"
    )
    time_horizon: Literal["LONG_TERM_DECISION", "WEEKLY_PURPOSE"] = Field(
        default="LONG_TERM_DECISION",
        description="Explicitly states whether this trade is a 'LONG_TERM_DECISION' (season-long/playoff investment) or for 'WEEKLY_PURPOSE' (short-term matchup/bye-week fill-in)",
    )
    time_horizon_detail: str = Field(
        default="",
        description="Detailed explanation of whether this trade pays sustained dividends rest-of-season or is an immediate weekly fix",
    )
    coach_conviction: str = Field(
        default="",
        description="The Head Coach's direct, persuasive argument convincing the manager why they should (or should not) pull the trigger on this trade",
    )
    playoff_schedule_impact: str = Field(
        default="",
        description="Evaluation of Weeks 15-17 schedule for acquired vs traded players",
    )
    reasoning: str = Field(description="Complete analytical justification for the verdict")
    counter_suggestion: Optional[str] = Field(
        default=None,
        description="Suggested counter-offer if trade has promise but is currently unbalanced",
    )
    injury_risk_alert: Optional[str] = Field(
        default=None,
        description="Health or practice alert if any incoming target is tagged DTD, Questionable, or Out",
    )
    target_injury_status: Optional[str] = Field(
        default=None,
        description="Current ESPN injury status of primary incoming target ('HEALTHY', 'DTD', 'QUESTIONABLE', 'OUT')",
    )
    generated_at: str = Field(
        default="",
        description="Date and time when trade evaluation was generated",
    )
    intelligence_backend: Optional[str] = Field(
        default=None,
        description="Active AI model identifier or 'deterministic_fallback'",
    )
    fallback_reason: Optional[str] = Field(
        default=None,
        description="Diagnostic error details if deterministic fallback was triggered",
    )


class MatchupReport(BaseModel):
    """Weekly matchup preview and scouting report."""

    league_id: int = Field(description="ESPN League ID")
    week: int = Field(description="Matchup week")
    opponent_name: str = Field(description="Opponent team name")
    projected_score_user: float = Field(description="User team projected points")
    projected_score_opponent: float = Field(description="Opponent team projected points")
    projected_margin: float = Field(
        description="Point differential (positive if user is favored, negative if underdog)"
    )
    win_probability: float = Field(
        ge=0.0, le=1.0, description="Estimated probability of victory (0.0 to 1.0)"
    )
    key_advantages: list[str] = Field(description="Positional or matchup advantages for user")
    key_vulnerabilities: list[str] = Field(
        description="Areas where opponent has positional or floor/ceiling edge"
    )
    weather_and_vegas_factors: list[str] = Field(
        description="Game-environment notes: outdoor rain/wind, high implied game totals"
    )
    strategic_summary: str = Field(
        description="High-level scouting report and primary path to victory"
    )
    intelligence_backend: Optional[str] = Field(
        default=None,
        description="Active AI model identifier or 'deterministic_fallback'",
    )
    fallback_reason: Optional[str] = Field(
        default=None,
        description="Diagnostic error details if deterministic fallback was triggered",
    )


class TradeProposal(BaseModel):
    """Actionable trade proposal that user should initiate."""

    target_team_id: int = Field(description="ESPN Team ID of the opposing team to trade with")
    target_team_name: str = Field(description="Name of opposing team")
    target_manager: str = Field(description="Owner/manager name of opposing team")
    giving_players: list[str] = Field(description="Players you send from your surplus/depth")
    receiving_players: list[str] = Field(description="Players you acquire to upgrade starting lineup")
    net_vorp_gain: float = Field(description="Estimated net weekly VORP improvement for your team")
    your_lineup_upgrade: str = Field(description="How this specifically improves your starting lineup")
    why_target_accepts: str = Field(description="Why this trade solves a key deficiency for the opponent")
    negotiation_pitch: str = Field(description="Ready-to-send message to pitch this trade in fantasy chat")
    time_horizon: Literal["LONG_TERM_DECISION", "WEEKLY_PURPOSE"] = Field(
        default="LONG_TERM_DECISION",
        description="Explicitly states whether this trade is a 'LONG_TERM_DECISION' (season-long/playoff upgrade) or for 'WEEKLY_PURPOSE' (immediate weekly matchup need)",
    )
    time_horizon_detail: str = Field(
        default="",
        description="Detailed explanation of whether this trade pays dividends rest-of-season or addresses immediate weekly needs",
    )
    coach_conviction: str = Field(
        default="",
        description="The Head Coach's direct, persuasive argument convincing the manager why they should initiate this trade",
    )
    injury_risk_alert: Optional[str] = Field(
        default=None,
        description="Health or practice alert if any incoming target is tagged DTD or Questionable (e.g. '⚠️ INJURY WATCH: Player is currently DTD/Questionable.')",
    )
    target_injury_status: Optional[str] = Field(
        default=None,
        description="Current ESPN injury status of primary incoming target ('HEALTHY', 'DTD', 'QUESTIONABLE')",
    )


class LeagueTradeReport(BaseModel):
    """Collection of proactive trade proposals across the entire league."""

    league_id: int = Field(description="ESPN League ID")
    week: int = Field(description="Current NFL week")
    is_trade_recommended: bool = Field(
        default=True,
        description="Whether any trades are actively recommended this week",
    )
    coach_verdict: Literal["HOLD_ROSTER", "PROPOSE_TRADES"] = Field(
        default="PROPOSE_TRADES",
        description="Head coach verdict: HOLD_ROSTER if no trades are warranted, or PROPOSE_TRADES",
    )
    hold_roster_reasoning: Optional[str] = Field(
        default=None,
        description="Detailed coaching reasoning if holding the roster is recommended",
    )
    proposals: list[TradeProposal] = Field(
        default_factory=list,
        description="Top recommended win-win trade proposals to initiate, empty if holding roster",
    )
    market_overview: str = Field(
        description="Strategic analysis of your team's positional surpluses and market trade targets"
    )
    generated_at: str = Field(
        default="",
        description="Date and time when trade proposals were generated",
    )
    intelligence_backend: Optional[str] = Field(
        default=None,
        description="Active AI model identifier or 'deterministic_fallback'",
    )
    fallback_reason: Optional[str] = Field(
        default=None,
        description="Diagnostic error details if deterministic fallback was triggered",
    )


class RecapPlayerPerformance(BaseModel):
    """Player performance entry in the weekly recap."""

    player_name: str = Field(description="Player full name")
    position: str = Field(description="Position (QB, RB, WR, TE, K, D/ST)")
    team: str = Field(description="NFL team abbreviation")
    slot: str = Field(description="Lineup slot (e.g. QB, RB, WR, FLEX, BE)")
    actual_points: float = Field(description="Actual points scored")
    projected_points: float = Field(description="Projected points before game")
    point_differential: float = Field(description="Actual minus projected points")
    verdict_comment: str = Field(
        description="Veteran coach commentary analyzing why the player performed this way"
    )


class MissedOpportunity(BaseModel):
    """Suboptimal start decision or points left on the bench."""

    bench_player: str = Field(description="Bench player who overperformed")
    bench_points: float = Field(description="Points scored by bench player")
    started_player: str = Field(description="Starter at same position/flex who scored less")
    starter_points: float = Field(description="Points scored by starter")
    points_differential: float = Field(description="Points left on bench (bench minus starter)")
    lesson: str = Field(description="Actionable coaching takeaway for future lineup setting")


class WeeklyRecapReport(BaseModel):
    """Post-game weekly recap, film room review, and lessons learned."""

    league_id: int = Field(description="ESPN League ID")
    league_name: str = Field(description="League name")
    week: int = Field(description="NFL Week number")
    matchup_status: Literal["FINAL", "IN_PROGRESS", "PRE_KICKOFF"] = Field(
        default="FINAL", description="Whether the matchup is final, in progress, or pre-kickoff"
    )
    result: Literal["WIN", "LOSS", "TIE", "IN_PROGRESS", "PRE_KICKOFF"] = Field(
        description="Matchup outcome for the user team"
    )
    completed_starters_count: int = Field(
        default=0, description="Number of starting players whose games have finished"
    )
    total_starters_count: int = Field(
        default=9, description="Total number of starting roster slots"
    )
    user_team_name: str = Field(description="User team name")
    user_score: float = Field(description="User team actual points scored")
    user_projected: float = Field(description="User team projected points")
    opponent_team_name: str = Field(description="Opponent team name")
    opponent_score: float = Field(description="Opponent team actual points scored")
    opponent_projected: float = Field(description="Opponent team projected points")
    score_margin: float = Field(description="User score minus opponent score")

    optimal_lineup_points: float = Field(
        description="Highest possible score user could have achieved with optimal starter choices"
    )
    points_left_on_bench: float = Field(
        description="Optimal lineup points minus actual user score"
    )

    coach_game_summary: str = Field(
        description="Seasoned veteran coach post-game press conference or mid-week matchup assessment"
    )
    game_balls: list[RecapPlayerPerformance] = Field(
        default_factory=list,
        description="Top performers / MVP choices that delivered big wins",
    )
    missed_opportunities: list[MissedOpportunity] = Field(
        default_factory=list,
        description="Points left on the bench and suboptimal start/sit decisions (completed games only)",
    )
    busts: list[RecapPlayerPerformance] = Field(
        default_factory=list,
        description="Starters who drastically underperformed projections (completed games only)",
    )
    upcoming_starters: list[RecapPlayerPerformance] = Field(
        default_factory=list,
        description="Starters whose games have not kicked off yet (in-progress state)",
    )
    lessons_learned: list[str] = Field(
        default_factory=list,
        description="Tactical coaching lessons learned to apply to future weeks",
    )
    next_week_priorities: list[str] = Field(
        default_factory=list,
        description="Immediate priorities for Tuesday night waiver claims and trades",
    )
    generated_at: str = Field(
        default="",
        description="Date and time when recap was generated",
    )
    intelligence_backend: Optional[str] = Field(
        default=None,
        description="Active AI model identifier or 'deterministic_fallback'",
    )
    fallback_reason: Optional[str] = Field(
        default=None,
        description="Diagnostic error details if deterministic fallback was triggered",
    )

