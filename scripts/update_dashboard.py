"""Weekly dashboard calculations and insights."""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any


@dataclass
class TrainingWeek:
    """Aggregated training metrics for one week."""

    label: str = ""
    sessions: int = 0
    active_days: int = 0
    running_km: float = 0.0
    longest_run_km: float = 0.0
    running_count: int = 0
    gym_sessions: int = 0
    gym_volume: float = 0.0
    gym_volume_per_session: float = 0.0
    feeling_avg: float = 0.0
    feeling_pct: float = 0.0
    tough_sessions: int = 0
    total_duration_min: int = 0


@dataclass
class HealthWeek:
    """Aggregated health metrics for one week."""

    label: str = ""
    avg_sleep_hours: float = 0.0
    sleep_quality_mode: str = ""
    avg_resting_hr: float = 0.0
    avg_steps: float = 0.0
    avg_body_battery: float = 0.0
    sick_days: int = 0
    injured_days: int = 0
    rest_days: int = 0
    entries: int = 0


@dataclass
class RunningPeriod:
    """Aggregated running performance metrics for one period."""

    label: str = ""
    run_count: int = 0
    total_km: float = 0.0
    total_duration_min: int = 0
    avg_power_w: float = 0.0
    total_rss: float = 0.0
    avg_rss_per_run: float = 0.0
    avg_critical_power_w: float = 0.0
    avg_cadence_spm: float = 0.0
    avg_stride_length_m: float = 0.0
    avg_ground_contact_ms: float = 0.0
    avg_vertical_oscillation_cm: float = 0.0
    avg_leg_spring_stiffness: float = 0.0
    avg_rpe: float = 0.0
    avg_hr: float = 0.0
    power_to_hr_ratio: float = 0.0
    avg_pace_min_per_km: float = 0.0


@dataclass
class TrainingLoad:
    """Training load and ACWR analysis."""

    label: str = ""
    weekly_rss: float = 0.0
    acute_load: float = 0.0
    chronic_load: float = 0.0
    acwr: float = 0.0
    load_status: str = ""


# Week boundaries
# ---------------------------------------------------------------------------

FEELING_MAP: dict[str, int] = {
    "Great": 5,
    "Good": 4,
    "Okay": 3,
    "Tired": 2,
    "Exhausted": 1,
}

RUNNING_TYPES = {"Running"}
GYM_TYPES = {"Gym-Strength", "Gym-Crossfit"}
TOUGH_FEELINGS = {"Tired", "Exhausted"}


def get_week_boundaries(today: date) -> list[tuple[date, date, str]]:
    """Return 4 (monday, sunday, label) tuples for the last 4 weeks, most recent first."""
    return get_period_boundaries(today, "week", 4)


def get_period_boundaries(
    today: date, period_type: str, count: int
) -> list[tuple[date, date, str]]:
    """Return (start, end, label) tuples for the last N periods, most recent first.

    period_type: "week", "month", "quarter", "year"
    """
    periods: list[tuple[date, date, str]] = []

    if period_type == "week":
        current_monday = today - timedelta(days=today.weekday())
        for i in range(count):
            monday = current_monday - timedelta(weeks=i)
            sunday = monday + timedelta(days=6)
            label = f"{monday.strftime('%b %d')} – {sunday.strftime('%b %d')}"
            periods.append((monday, sunday, label))

    elif period_type == "month":
        y, m = today.year, today.month
        for _ in range(count):
            first = date(y, m, 1)
            last_day = calendar.monthrange(y, m)[1]
            last = date(y, m, last_day)
            label = first.strftime("%b %Y")
            periods.append((first, last, label))
            m -= 1
            if m < 1:
                m = 12
                y -= 1

    elif period_type == "quarter":
        q = (today.month - 1) // 3 + 1
        y = today.year
        for _ in range(count):
            first_month = (q - 1) * 3 + 1
            last_month = first_month + 2
            first = date(y, first_month, 1)
            last_day = calendar.monthrange(y, last_month)[1]
            last = date(y, last_month, last_day)
            label = f"Q{q} {y}"
            periods.append((first, last, label))
            q -= 1
            if q < 1:
                q = 4
                y -= 1

    elif period_type == "year":
        y = today.year
        for _ in range(count):
            first = date(y, 1, 1)
            last = date(y, 12, 31)
            label = str(y)
            periods.append((first, last, label))
            y -= 1

    return periods


def group_by_period(
    records: list[dict[str, Any]],
    periods: list[tuple[date, date, str]],
    date_key: str = "date",
) -> list[list[dict[str, Any]]]:
    """Bucket records into periods. Returns one list per period, same order."""
    buckets: list[list[dict[str, Any]]] = [[] for _ in periods]
    for record in records:
        d = record.get(date_key)
        if d is None:
            continue
        if isinstance(d, str):
            d = date.fromisoformat(d)
        for idx, (start, end, _label) in enumerate(periods):
            if start <= d <= end:
                buckets[idx].append(record)
                break
    return buckets


# Alias for backwards compatibility
group_by_week = group_by_period


def _safe_avg(values: list[float]) -> float:
    """Average of non-None numeric values. Returns 0.0 if empty."""
    if not values:
        return 0.0
    return round(sum(values) / len(values), 1)


def calculate_training_week(records: list[dict[str, Any]], label: str) -> TrainingWeek:
    """Compute training metrics for one week's records."""
    tw = TrainingWeek(label=label)
    tw.sessions = len(records)

    active_dates: set[str] = set()
    run_distances: list[float] = []
    gym_volumes: list[float] = []
    feeling_scores: list[int] = []

    for r in records:
        d = r.get("date")
        if d:
            active_dates.add(str(d)[:10])

        training_type = r.get("training_type") or ""
        duration = r.get("duration_min") or 0
        distance = r.get("distance_km") or 0.0
        volume = r.get("volume_kg") or 0.0
        feeling = r.get("feeling")

        tw.total_duration_min += int(duration)

        if training_type in RUNNING_TYPES:
            tw.running_count += 1
            tw.running_km += float(distance)
            run_distances.append(float(distance))

        if training_type in GYM_TYPES:
            tw.gym_sessions += 1
            tw.gym_volume += float(volume)
            gym_volumes.append(float(volume))

        if feeling:
            score = FEELING_MAP.get(feeling)
            if score is not None:
                feeling_scores.append(score)
            if feeling in TOUGH_FEELINGS:
                tw.tough_sessions += 1

    tw.active_days = len(active_dates)
    tw.running_km = round(tw.running_km, 1)
    tw.longest_run_km = round(max(run_distances), 1) if run_distances else 0.0
    tw.gym_volume = round(tw.gym_volume, 1)
    tw.gym_volume_per_session = (
        round(tw.gym_volume / tw.gym_sessions, 1) if tw.gym_sessions > 0 else 0.0
    )
    tw.feeling_avg = _safe_avg([float(s) for s in feeling_scores])

    # Feeling %: proportion of Good/Great sessions
    good_great = sum(1 for f in feeling_scores if f >= 4)
    tw.feeling_pct = round(good_great / len(feeling_scores) * 100, 0) if feeling_scores else 0.0

    return tw


def _most_common(values: list[str]) -> str:
    """Return the most common value in a list, or empty string if empty."""
    if not values:
        return ""
    counts: dict[str, int] = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    return max(counts, key=lambda k: counts[k])


def calculate_health_week(records: list[dict[str, Any]], label: str) -> HealthWeek:
    """Compute health metrics for one week's records."""
    hw = HealthWeek(label=label)
    hw.entries = len(records)

    sleep_hours: list[float] = []
    sleep_qualities: list[str] = []
    resting_hrs: list[float] = []
    steps_vals: list[float] = []
    battery_vals: list[float] = []

    for r in records:
        if r.get("sleep_hours") is not None:
            sleep_hours.append(float(r["sleep_hours"]))
        if r.get("sleep_quality"):
            sleep_qualities.append(str(r["sleep_quality"]))
        if r.get("resting_hr") is not None:
            resting_hrs.append(float(r["resting_hr"]))
        if r.get("steps") is not None:
            steps_vals.append(float(r["steps"]))
        if r.get("body_battery") is not None:
            battery_vals.append(float(r["body_battery"]))

        status = r.get("status") or ""
        if status == "Sick":
            hw.sick_days += 1
        elif status == "Injured":
            hw.injured_days += 1
        elif status == "Rest Day":
            hw.rest_days += 1

    hw.avg_sleep_hours = _safe_avg(sleep_hours)
    hw.sleep_quality_mode = _most_common(sleep_qualities)
    hw.avg_resting_hr = _safe_avg(resting_hrs)
    hw.avg_steps = _safe_avg(steps_vals)
    hw.avg_body_battery = _safe_avg(battery_vals)

    return hw


def calculate_running_period(records: list[dict[str, Any]], label: str) -> RunningPeriod:
    """Compute running performance metrics for one period's records."""
    rp = RunningPeriod(label=label)

    runs = [r for r in records if r.get("training_type") in RUNNING_TYPES]
    rp.run_count = len(runs)
    if not runs:
        return rp

    power_vals: list[float] = []
    rss_vals: list[float] = []
    cp_vals: list[float] = []
    cadence_vals: list[float] = []
    stride_vals: list[float] = []
    gct_vals: list[float] = []
    vosc_vals: list[float] = []
    lss_vals: list[float] = []
    rpe_vals: list[float] = []
    hr_vals: list[float] = []

    for r in runs:
        distance = r.get("distance_km") or 0.0
        duration = r.get("duration_min") or 0
        rp.total_km += float(distance)
        rp.total_duration_min += int(duration)

        if r.get("power_w") is not None:
            power_vals.append(float(r["power_w"]))
        if r.get("rss") is not None:
            rss_vals.append(float(r["rss"]))
            rp.total_rss += float(r["rss"])
        if r.get("critical_power_w") is not None:
            cp_vals.append(float(r["critical_power_w"]))
        if r.get("cadence_spm") is not None:
            cadence_vals.append(float(r["cadence_spm"]))
        if r.get("stride_length_m") is not None:
            stride_vals.append(float(r["stride_length_m"]))
        if r.get("ground_contact_ms") is not None:
            gct_vals.append(float(r["ground_contact_ms"]))
        if r.get("vertical_oscillation_cm") is not None:
            vosc_vals.append(float(r["vertical_oscillation_cm"]))
        if r.get("leg_spring_stiffness") is not None:
            lss_vals.append(float(r["leg_spring_stiffness"]))
        if r.get("rpe") is not None:
            rpe_vals.append(float(r["rpe"]))
        if r.get("avg_hr") is not None:
            hr_vals.append(float(r["avg_hr"]))

    rp.total_km = round(rp.total_km, 1)
    rp.total_rss = round(rp.total_rss, 1)
    rp.avg_rss_per_run = round(rp.total_rss / rp.run_count, 1) if rp.run_count else 0.0
    rp.avg_power_w = _safe_avg(power_vals)
    rp.avg_critical_power_w = _safe_avg(cp_vals)
    rp.avg_cadence_spm = _safe_avg(cadence_vals)
    rp.avg_stride_length_m = _safe_avg(stride_vals)
    rp.avg_ground_contact_ms = _safe_avg(gct_vals)
    rp.avg_vertical_oscillation_cm = _safe_avg(vosc_vals)
    rp.avg_leg_spring_stiffness = _safe_avg(lss_vals)
    rp.avg_rpe = _safe_avg(rpe_vals)
    rp.avg_hr = _safe_avg(hr_vals)
    rp.power_to_hr_ratio = (
        round(rp.avg_power_w / rp.avg_hr, 2) if rp.avg_hr > 0 and rp.avg_power_w > 0 else 0.0
    )
    rp.avg_pace_min_per_km = (
        round(rp.total_duration_min / rp.total_km, 2) if rp.total_km > 0 else 0.0
    )

    return rp


# ---------------------------------------------------------------------------
# Training load & ACWR (pure)
# ---------------------------------------------------------------------------


def calculate_training_load(running_periods: list[RunningPeriod]) -> TrainingLoad:
    """Calculate ACWR from weekly running periods (most recent first)."""
    tl = TrainingLoad()
    if not running_periods:
        return tl

    tl.acute_load = running_periods[0].total_rss
    tl.weekly_rss = tl.acute_load

    chronic_periods = running_periods[1:4] if len(running_periods) > 1 else []
    if chronic_periods:
        tl.chronic_load = round(
            sum(rp.total_rss for rp in chronic_periods) / len(chronic_periods), 1
        )
    else:
        tl.chronic_load = tl.acute_load

    tl.acwr = round(tl.acute_load / tl.chronic_load, 2) if tl.chronic_load > 0 else 0.0

    if tl.acwr < 0.8:
        tl.load_status = "detraining"
    elif tl.acwr <= 1.3:
        tl.load_status = "optimal"
    elif tl.acwr <= 1.5:
        tl.load_status = "caution"
    else:
        tl.load_status = "danger"

    tl.label = f"ACWR {tl.acwr} ({tl.load_status})"
    return tl


def detect_overreaching(
    load: TrainingLoad,
    health_weeks: list[HealthWeek],
) -> list[str]:
    """Flag potential overreaching: high ACWR + declining health markers."""
    warnings: list[str] = []
    if load.acwr < 1.3 or len(health_weeks) < 2:
        return warnings

    current_hw = health_weeks[0]
    prior_hw = health_weeks[1:]

    avg_battery = _safe_avg([hw.avg_body_battery for hw in prior_hw])
    if avg_battery > 0 and current_hw.avg_body_battery < avg_battery * 0.9:
        warnings.append(
            f"Body battery declining ({current_hw.avg_body_battery} vs avg {avg_battery}) "
            f"with high training load (ACWR {load.acwr})"
        )

    avg_sleep = _safe_avg([hw.avg_sleep_hours for hw in prior_hw])
    if avg_sleep > 0 and current_hw.avg_sleep_hours < avg_sleep * 0.9:
        warnings.append(
            f"Sleep declining ({current_hw.avg_sleep_hours}h vs avg {avg_sleep}h) "
            f"with high training load"
        )

    avg_hr = _safe_avg([hw.avg_resting_hr for hw in prior_hw])
    if avg_hr > 0 and current_hw.avg_resting_hr > avg_hr * 1.1:
        warnings.append(
            f"Resting HR elevated ({current_hw.avg_resting_hr} vs avg {avg_hr}) "
            f"with high training load"
        )

    return warnings


# ---------------------------------------------------------------------------
# Trend / insight generation (pure)
# ---------------------------------------------------------------------------


def trend_direction(current: float, previous_avg: float) -> str:
    """Return 'up', 'down', or 'stable' comparing current to previous average."""
    if previous_avg == 0:
        return "stable" if current == 0 else "up"
    pct_change = (current - previous_avg) / abs(previous_avg)
    if pct_change > 0.05:
        return "up"
    if pct_change < -0.05:
        return "down"
    return "stable"


def _trend_arrow(direction: str) -> str:
    """Return an arrow character for the trend direction."""
    return {"up": "\u2191", "down": "\u2193", "stable": "\u2192"}.get(direction, "")


def generate_training_insights(weeks: list[TrainingWeek]) -> list[str]:
    """Generate insight strings comparing current week to prior 3-week avg."""
    if not weeks:
        return []

    current = weeks[0]
    prior = weeks[1:] if len(weeks) > 1 else []

    insights: list[str] = []

    if prior:
        avg_sessions = _safe_avg([float(w.sessions) for w in prior])
        d = trend_direction(float(current.sessions), avg_sessions)
        insights.append(f"{_trend_arrow(d)} Sessions: {current.sessions} (avg {avg_sessions})")

        avg_duration = _safe_avg([float(w.total_duration_min) for w in prior])
        d = trend_direction(float(current.total_duration_min), avg_duration)
        insights.append(
            f"{_trend_arrow(d)} Duration: {current.total_duration_min}min (avg {avg_duration}min)"
        )

        avg_volume = _safe_avg([float(w.gym_volume) for w in prior])
        d = trend_direction(current.gym_volume, avg_volume)
        insights.append(
            f"{_trend_arrow(d)} Gym volume: {current.gym_volume}kg (avg {avg_volume}kg)"
        )

        avg_running = _safe_avg([float(w.running_km) for w in prior])
        d = trend_direction(current.running_km, avg_running)
        insights.append(f"{_trend_arrow(d)} Running: {current.running_km}km (avg {avg_running}km)")
    else:
        insights.append(f"Sessions: {current.sessions}")
        insights.append(f"Duration: {current.total_duration_min}min")
        insights.append(f"Gym volume: {current.gym_volume}kg")
        insights.append(f"Running: {current.running_km}km")

    return insights


def generate_health_insights(weeks: list[HealthWeek]) -> list[str]:
    """Generate insight strings comparing current week to prior 3-week avg."""
    if not weeks:
        return []

    current = weeks[0]
    prior = weeks[1:] if len(weeks) > 1 else []

    insights: list[str] = []

    if prior:
        avg_sleep = _safe_avg([w.avg_sleep_hours for w in prior])
        d = trend_direction(current.avg_sleep_hours, avg_sleep)
        insights.append(f"{_trend_arrow(d)} Sleep: {current.avg_sleep_hours}h (avg {avg_sleep}h)")

        avg_hr = _safe_avg([w.avg_resting_hr for w in prior])
        d = trend_direction(current.avg_resting_hr, avg_hr)
        arrow = _trend_arrow(d)
        insights.append(f"{arrow} Resting HR: {current.avg_resting_hr}bpm (avg {avg_hr}bpm)")

        avg_steps = _safe_avg([w.avg_steps for w in prior])
        d = trend_direction(current.avg_steps, avg_steps)
        insights.append(f"{_trend_arrow(d)} Steps: {current.avg_steps} (avg {avg_steps})")

        avg_battery = _safe_avg([w.avg_body_battery for w in prior])
        d = trend_direction(current.avg_body_battery, avg_battery)
        insights.append(
            f"{_trend_arrow(d)} Body battery: {current.avg_body_battery} (avg {avg_battery})"
        )
    else:
        insights.append(f"Sleep: {current.avg_sleep_hours}h")
        insights.append(f"Resting HR: {current.avg_resting_hr}bpm")
        insights.append(f"Steps: {current.avg_steps}")
        insights.append(f"Body battery: {current.avg_body_battery}")

    return insights


def generate_training_takeaway(weeks: list[TrainingWeek]) -> str:
    """Generate a brief takeaway for training trends."""
    if not weeks or not weeks[0].sessions:
        return "No training data this week."

    current = weeks[0]
    parts: list[str] = []

    parts.append(f"{current.sessions} sessions, {current.active_days} active days")

    if current.gym_volume > 0:
        parts.append(f"{current.gym_volume}kg gym volume")
    if current.running_km > 0:
        parts.append(f"{current.running_km}km running")
    if current.feeling_avg > 0:
        parts.append(f"avg feeling {current.feeling_avg}/5")

    return "This week: " + ", ".join(parts) + "."


def generate_health_takeaway(weeks: list[HealthWeek]) -> str:
    """Generate a brief takeaway for health trends."""
    if not weeks or not weeks[0].entries:
        return "No health data this week."

    current = weeks[0]
    parts: list[str] = []

    if current.avg_sleep_hours > 0:
        parts.append(f"{current.avg_sleep_hours}h avg sleep")
    if current.avg_resting_hr > 0:
        parts.append(f"{current.avg_resting_hr}bpm resting HR")
    if current.avg_steps > 0:
        parts.append(f"{current.avg_steps} avg steps")
    if current.sick_days > 0:
        parts.append(f"{current.sick_days} sick days")

    if not parts:
        return "Health data logged but no specific metrics this week."

    return "This week: " + ", ".join(parts) + "."


# ---------------------------------------------------------------------------
# Themed insight generators (pure)
# ---------------------------------------------------------------------------


def generate_running_power_insight(periods: list[RunningPeriod]) -> str:
    """Generate power and load insight for running performance."""
    if not periods or periods[0].run_count == 0:
        return "No running data this period."

    current = periods[0]
    lines: list[str] = []
    lines.append(f"Avg Power: {_format_num(current.avg_power_w)}W")
    rss_per_run = _format_num(current.avg_rss_per_run)
    lines.append(f"Total RSS: {_format_num(current.total_rss)} ({rss_per_run}/run)")

    if len(periods) > 1:
        prior = periods[1:]
        avg_power = _safe_avg([p.avg_power_w for p in prior])
        d = trend_direction(current.avg_power_w, avg_power)
        lines.append(f"{_trend_arrow(d)} Power vs prior: {_format_num(avg_power)}W avg")

        avg_rss = _safe_avg([p.total_rss for p in prior])
        d = trend_direction(current.total_rss, avg_rss)
        lines.append(f"{_trend_arrow(d)} Load vs prior: {_format_num(avg_rss)} RSS avg")

    if current.power_to_hr_ratio > 0:
        lines.append(f"Power:HR ratio: {_format_num(current.power_to_hr_ratio, 2)}")

    return "\n".join(lines)


def generate_running_biomechanics_insight(periods: list[RunningPeriod]) -> str:
    """Generate biomechanics insight for running performance."""
    if not periods or periods[0].run_count == 0:
        return "No running biomechanics data."

    current = periods[0]
    lines: list[str] = []

    if current.avg_cadence_spm > 0:
        lines.append(f"Cadence: {_format_num(current.avg_cadence_spm)} spm")
    if current.avg_stride_length_m > 0:
        lines.append(f"Stride: {_format_num(current.avg_stride_length_m, 2)}m")
    if current.avg_ground_contact_ms > 0:
        lines.append(f"Ground Contact: {_format_num(current.avg_ground_contact_ms)}ms")
    if current.avg_vertical_oscillation_cm > 0:
        lines.append(f"Vert Oscillation: {_format_num(current.avg_vertical_oscillation_cm)}cm")
    if current.avg_leg_spring_stiffness > 0:
        lines.append(f"Leg Spring: {_format_num(current.avg_leg_spring_stiffness)}")

    if len(periods) > 1:
        prior = periods[1:]
        if current.avg_cadence_spm > 0:
            avg_cad = _safe_avg([p.avg_cadence_spm for p in prior])
            if avg_cad > 0:
                d = trend_direction(current.avg_cadence_spm, avg_cad)
                lines.append(f"{_trend_arrow(d)} Cadence vs prior: {_format_num(avg_cad)} spm")
        if current.avg_ground_contact_ms > 0:
            avg_gct = _safe_avg([p.avg_ground_contact_ms for p in prior])
            if avg_gct > 0:
                d = trend_direction(current.avg_ground_contact_ms, avg_gct)
                lines.append(f"{_trend_arrow(d)} GCT vs prior: {_format_num(avg_gct)}ms")

    return "\n".join(lines) if lines else "No biomechanics data available."


def generate_running_takeaway(periods: list[RunningPeriod]) -> str:
    """Generate a running-specific takeaway."""
    if not periods or periods[0].run_count == 0:
        return "No runs this period."

    current = periods[0]
    parts: list[str] = [f"{current.run_count} runs, {_format_num(current.total_km)}km"]
    if current.avg_power_w > 0:
        parts.append(f"{_format_num(current.avg_power_w)}W avg power")
    if current.avg_pace_min_per_km > 0:
        pace_min = int(current.avg_pace_min_per_km)
        pace_sec = int((current.avg_pace_min_per_km - pace_min) * 60)
        parts.append(f"{pace_min}:{pace_sec:02d}/km avg pace")
    if current.avg_rpe > 0:
        parts.append(f"RPE {_format_num(current.avg_rpe)}")

    return "Running: " + ", ".join(parts) + "."


def generate_sleep_insight(health_weeks: list[HealthWeek]) -> str:
    """Generate sleep-specific insight."""
    if not health_weeks or health_weeks[0].entries == 0:
        return "No sleep data."

    current = health_weeks[0]
    lines: list[str] = [f"Avg: {_format_num(current.avg_sleep_hours)}h"]
    if current.sleep_quality_mode:
        lines.append(f"Quality: {current.sleep_quality_mode}")

    if len(health_weeks) > 1:
        prior = health_weeks[1:]
        avg_sleep = _safe_avg([hw.avg_sleep_hours for hw in prior])
        d = trend_direction(current.avg_sleep_hours, avg_sleep)
        lines.append(f"{_trend_arrow(d)} vs prior avg {_format_num(avg_sleep)}h")

    return "\n".join(lines)


def generate_hr_insight(health_weeks: list[HealthWeek]) -> str:
    """Generate resting HR insight."""
    if not health_weeks or health_weeks[0].entries == 0:
        return "No HR data."

    current = health_weeks[0]
    lines: list[str] = [f"Avg: {_format_num(current.avg_resting_hr)} bpm"]

    if len(health_weeks) > 1:
        prior = health_weeks[1:]
        avg_hr = _safe_avg([hw.avg_resting_hr for hw in prior])
        d = trend_direction(current.avg_resting_hr, avg_hr)
        # Lower HR is better
        color_hint = "good" if d == "down" else ("watch" if d == "up" else "stable")
        lines.append(f"{_trend_arrow(d)} vs prior avg {_format_num(avg_hr)} bpm ({color_hint})")

    return "\n".join(lines)


def generate_recovery_health_insight(health_weeks: list[HealthWeek]) -> str:
    """Generate recovery/body battery insight."""
    if not health_weeks or health_weeks[0].entries == 0:
        return "No recovery data."

    current = health_weeks[0]
    lines: list[str] = []
    if current.avg_body_battery > 0:
        lines.append(f"Body Battery: {_format_num(current.avg_body_battery)}")
    if current.avg_steps > 0:
        lines.append(f"Avg Steps: {_format_num(current.avg_steps, 0)}")
    if current.sick_days > 0:
        lines.append(f"Sick days: {current.sick_days}")
    if current.rest_days > 0:
        lines.append(f"Rest days: {current.rest_days}")

    if len(health_weeks) > 1:
        prior = health_weeks[1:]
        avg_battery = _safe_avg([hw.avg_body_battery for hw in prior])
        if avg_battery > 0 and current.avg_body_battery > 0:
            d = trend_direction(current.avg_body_battery, avg_battery)
            lines.append(f"{_trend_arrow(d)} Battery vs prior: {_format_num(avg_battery)}")

    return "\n".join(lines) if lines else "No recovery data available."


def generate_running_trend_insight(
    weeks: list[TrainingWeek], running_periods: list[RunningPeriod]
) -> str:
    """Generate running trend insight for training callouts."""
    if not weeks or not running_periods or running_periods[0].run_count == 0:
        return "No running data."

    current_rp = running_periods[0]
    current_tw = weeks[0]
    lines: list[str] = [f"{current_rp.run_count} runs, {_format_num(current_rp.total_km)}km"]
    if current_tw.longest_run_km > 0:
        lines.append(f"Longest: {_format_num(current_tw.longest_run_km)}km")
    if current_rp.avg_power_w > 0:
        lines.append(f"Avg power: {_format_num(current_rp.avg_power_w)}W")

    if len(weeks) > 1:
        avg_km = _safe_avg([w.running_km for w in weeks[1:]])
        d = trend_direction(current_tw.running_km, avg_km)
        lines.append(f"{_trend_arrow(d)} Volume vs prior: {_format_num(avg_km)}km")

    return "\n".join(lines)


def generate_strength_insight(weeks: list[TrainingWeek]) -> str:
    """Generate strength training insight."""
    if not weeks:
        return "No training data."

    current = weeks[0]
    if current.gym_sessions == 0:
        return "No gym sessions this period."

    lines: list[str] = [
        f"{current.gym_sessions} sessions, {_format_num(current.gym_volume)}kg total"
    ]
    if current.gym_volume_per_session > 0:
        lines.append(f"{_format_num(current.gym_volume_per_session)}kg/session")

    if len(weeks) > 1:
        prior = weeks[1:]
        avg_vol = _safe_avg([w.gym_volume for w in prior])
        d = trend_direction(current.gym_volume, avg_vol)
        lines.append(f"{_trend_arrow(d)} Volume vs prior: {_format_num(avg_vol)}kg")

    return "\n".join(lines)


def generate_recovery_insight(weeks: list[TrainingWeek], health_weeks: list[HealthWeek]) -> str:
    """Generate recovery signal from training + health data."""
    if not weeks:
        return "No data."

    current_tw = weeks[0]
    lines: list[str] = []

    if current_tw.feeling_pct > 0:
        lines.append(f"Feeling good/great: {_format_num(current_tw.feeling_pct)}%")
    if current_tw.tough_sessions > 0:
        lines.append(f"Tough sessions: {current_tw.tough_sessions}")

    if health_weeks and health_weeks[0].entries > 0:
        hw = health_weeks[0]
        if hw.avg_body_battery > 0:
            lines.append(f"Body battery: {_format_num(hw.avg_body_battery)}")
        if hw.avg_resting_hr > 0:
            lines.append(f"Resting HR: {_format_num(hw.avg_resting_hr)} bpm")

    return "\n".join(lines) if lines else "No recovery data."


def generate_correlation_insights(
    weeks: list[TrainingWeek],
    health_weeks: list[HealthWeek],
    running_periods: list[RunningPeriod],
    load: TrainingLoad,
) -> str:
    """Generate health-training correlation insights."""
    lines: list[str] = []

    if load.acwr > 0:
        lines.append(f"Training load: ACWR {load.acwr} ({load.load_status})")
        if load.load_status == "optimal":
            lines.append("Training load is in the optimal zone (0.8-1.3)")
        elif load.load_status == "caution":
            lines.append("Training load is elevated — monitor recovery closely")
        elif load.load_status == "danger":
            lines.append("Training load spike detected — high injury risk")
        elif load.load_status == "detraining":
            lines.append("Training load is low — consider increasing volume")

    if weeks and health_weeks and len(weeks) > 1 and len(health_weeks) > 1:
        current_tw = weeks[0]
        current_hw = health_weeks[0]
        prior_tw = weeks[1:]
        prior_hw = health_weeks[1:]

        avg_dur = _safe_avg([float(w.total_duration_min) for w in prior_tw])
        avg_battery = _safe_avg([hw.avg_body_battery for hw in prior_hw])

        if avg_dur > 0 and avg_battery > 0:
            dur_trend = trend_direction(float(current_tw.total_duration_min), avg_dur)
            bat_trend = trend_direction(current_hw.avg_body_battery, avg_battery)

            if dur_trend == "up" and bat_trend == "down":
                lines.append(
                    "Training volume up while body battery declining — watch for overtraining"
                )
            elif dur_trend == "up" and bat_trend == "up":
                lines.append("Training volume and recovery both improving — good adaptation")

    return "\n".join(lines) if lines else "Insufficient data for correlation analysis."


def _format_num(value: float, decimals: int = 1) -> str:
    """Format a number, showing integer if whole."""
    if value == int(value):
        return str(int(value))
    return f"{value:.{decimals}f}"
