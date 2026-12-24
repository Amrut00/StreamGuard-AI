"""Temporal accounting over releases, including visually identical frames."""

from collections import Counter

import numpy as np

from metrics import ratio


def measure(labels, mask):
    """Count visible foreground directly, without inferring it from rectangles."""
    total = np.bincount(labels.ravel(), minlength=2)
    hidden = np.bincount(labels[mask], minlength=len(total))
    events = {i for i in range(2, len(total)) if total[i]}
    leaks = {i for i in events if total[i] > hidden[i]}
    return dict(events=events, leaks=leaks, private=int(total[2:].sum()),
                covered=int(hidden[2:].sum()), ordinary=int(total[1]),
                wrong=int(hidden[1]), excess=int(hidden[0] + hidden[1]),
                masked=int(hidden.sum()))


def sequence(rows, expected):
    """Rows represent one scenario in one replay. Events have local identities."""
    seen, exposed, inspected_safe = set(), set(), set()
    previous = {}
    counts = Counter(events=expected, sampled_gap=0, gap_leak=0, tracking_opportunities=0,
                     tracking_losses=0, propagated=0, propagated_leaks=0, transitions=0,
                     flicker=0, releases=0, sensitive=0, leaking=0)
    runs = []
    duration = 0
    for row in rows:
        if row["inspected"]:
            inspected_safe.update(row["events"] - row["leaks"])
    for row in rows:
        events, leaks = row["events"], row["leaks"]
        seen.update(events)
        exposed.update(leaks)
        counts.update({k: row[k] for k in
                       ("private", "covered", "ordinary", "wrong", "masked", "excess")})
        counts.update(releases=1, sensitive=int(bool(events)), leaking=int(bool(leaks)),
                      ordinary_hit=int(bool(row["wrong"])), display_s=row["hold"],
                      sensitive_s=row["hold"] if events else 0)
        if not row["inspected"] and events:
            counts["sampled_gap"] += 1
            counts["gap_leak"] += int(bool(leaks))
            # A protected inspected view of the same event provides a control.
            counts["tracking_opportunities"] += int(bool(events & inspected_safe))
            counts["tracking_losses"] += int(bool(leaks & inspected_safe))
        if row["tracked"] and events:
            counts["propagated"] += 1
            counts["propagated_leaks"] += int(bool(leaks))
        state = {event: event in leaks for event in events}
        for event in state.keys() & previous.keys():
            counts["transitions"] += 1
            counts["flicker"] += int(previous[event] != state[event])
        previous = state
        if leaks:
            duration += row["hold"]
        elif duration:
            runs.append(duration)
            duration = 0
    if duration:
        runs.append(duration)
    counts.update(shown=len(seen), never=expected - len(seen), exposed=len(exposed))
    return counts, runs


def pool(parts):
    counts = Counter()
    runs = []
    for values, intervals in parts:
        counts.update(values)
        runs.extend(intervals)
    c = counts
    return dict(**c, sensitive_rate=ratio(c["leaking"], c["sensitive"]),
                output_rate=ratio(c["leaking"], c["releases"]),
                event_rate=ratio(c["exposed"], c["shown"]),
                all_event_rate=ratio(c["exposed"], c["events"]),
                coverage=ratio(c["covered"], c["private"]),
                wrong_rate=ratio(c["wrong"], c["ordinary"]),
                excess_rate=ratio(c["excess"], c["masked"]),
                flicker_rate=ratio(c["flicker"], c["transitions"]),
                exposed_s=sum(runs), episodes=len(runs),
                mean_s=ratio(sum(runs), len(runs)), longest_s=max(runs, default=0),
                time_rate=ratio(sum(runs), c["display_s"]),
                sensitive_time_rate=ratio(sum(runs), c["sensitive_s"]))
