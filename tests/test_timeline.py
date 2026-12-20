from cricreel.highlights.timeline import balls_of, build


def reading(t, runs, wickets, over, n=4, name="LAKSHAY GERA"):
    return {
        "t": t, "t_last": t + n - 1, "n": n, "team": "Mount Ville XI",
        "runs": runs, "wickets": wickets, "over": over,
        "batters": [{"name": name, "runs": 5, "balls": 5, "striker": False},
                    {"name": "ANURAG MATHUR", "runs": 0, "balls": 0, "striker": False}],
        "bowler": {"name": "MANISH", "wickets": 0, "runs": 9, "overs": "1.0"},
    }


def innings(start, balls=12, base=0):
    return [reading(start + i * 10, base + i, 0, f"{i // 6}.{i % 6}") for i in range(balls)]


def test_balls_of():
    assert balls_of("8.2") == 50
    assert balls_of("8.7") is None
    assert balls_of("CRR") is None


def test_a_state_does_not_depend_on_how_a_name_was_read():
    rows = innings(0)
    rows.insert(3, reading(25, 2, 0, "0.2", n=3, name="LAKSAY GERA"))
    states = build(rows)
    assert [s["over"] for s in states][:4] == ["0.0", "0.1", "0.2", "0.3"]
    third = states[2]
    assert third["t"] == 20 and third["n"] == 7
    assert third["batters"][0]["name"] == "LAKSHAY GERA"


def test_a_single_odd_reading_and_a_score_that_goes_down_are_dropped():
    rows = innings(0)
    rows.insert(5, reading(45, 80, 0, "0.4", n=1))   # seen for one second
    rows.insert(9, reading(75, 1, 0, "0.1", n=2))    # goes back: a misread
    states = build(rows)
    assert [s["runs"] for s in states] == list(range(12))


def test_the_score_going_back_to_nothing_starts_the_second_innings():
    rows = innings(0, balls=30) + innings(1000, balls=12)
    states = build(rows)
    assert [s["innings"] for s in states].count(1) == 30
    assert [s["innings"] for s in states].count(2) == 12


def test_a_score_the_scorer_corrects_counts_once():
    from cricreel.highlights.events import classify

    def reading(t, runs, over, mine):
        return {"t": t, "t_last": t + 3, "n": 4, "team": "A", "runs": runs, "wickets": 2, "over": over,
                "batters": [{"name": "SIDDHARTH A", "runs": mine[0], "balls": mine[1], "striker": True},
                            {"name": "GAGAN JADEJA", "runs": 28, "balls": 18, "striker": False}],
                "bowler": None}
    rows = [reading(10 * i, 60 + i, f"{4 + i // 6}.{i % 6}", (0, 0)) for i in range(6)]
    rows += [
        reading(100, 83, "7.5", (0, 1)),
        reading(120, 84, "8.0", (1, 2)),   # entered as a single
        reading(126, 87, "8.0", (4, 2)),   # then changed to a four
        reading(160, 88, "8.1", (5, 3)),
    ]
    states = build(rows)
    assert [(s["runs"], s["over"], s["t"]) for s in states[-3:]] == [(83, "7.5", 100), (87, "8.0", 120), (88, "8.1", 160)]
    fours = [e for e in classify(states, [], match=None) if e.kind == "four"]
    assert [(e.over, e.player) for e in fours] == [("8.0", "SIDDHARTH A")]
