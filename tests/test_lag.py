from cricreel.overlay.lag import settled


def row(t, runs, balls):
    return {
        "t": t, "runs": 163, "wickets": 4, "over": "17.1",
        "batters": [{"name": "RACHIT AGARWAL", "runs": runs, "balls": balls}],
        "bowler": {"name": "ROHIT KAPOOR", "wickets": 0, "runs": 5, "overs": "1.1"},
    }


def test_a_reading_counts_only_after_it_repeats():
    readings = [
        row(1, 0, 0), row(2, 0, 0),
        row(3, 1, 1),  # one odd reading
        row(4, 0, 0), row(5, 0, 0),
        row(6, 0, 1), row(7, 0, 1),
    ]
    got = [item["t"] for item in settled(readings)]
    assert got == [2, 7]
