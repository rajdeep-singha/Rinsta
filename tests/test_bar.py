from cricreel.overlay.bar import parse_bar


def lines(pairs, y):
    return [{"text": text, "x": x, "y": y} for x, text in pairs]


def test_split_and_joined_figures():
    # 1:40:00 on the test match. Name and figures come back as separate words.
    bar = parse_bar([
        *lines([(0.04, "Mount Ville XI"), (0.19, "162-4"), (0.30, "17.1"),
                (0.47, "CRR: 9.44"), (0.81, "vs Mount_United_C...")], 0.65),
        *lines([(0.06, "ANURAG MATHUR"), (0.19, "22(14)"), (0.27, "RACHIT AGARWAL"),
                (0.40, "0(0)"), (0.50, "ROHIT KAPOOR"), (0.61, "0-5(1.1)"), (0.77, "OV.")], 0.33),
    ])
    assert (bar.runs, bar.wickets, bar.over, bar.team) == (162, 4, "17.1", "Mount Ville XI")
    assert [(b.name, b.runs, b.balls) for b in bar.batters] == [
        ("ANURAG MATHUR", 22, 14), ("RACHIT AGARWAL", 0, 0)]
    assert (bar.bowler.name, bar.bowler.wickets, bar.bowler.runs, bar.bowler.overs) == ("ROHIT KAPOOR", 0, 5, "1.1")


def test_name_and_figures_in_one_word_and_the_striker_mark():
    bar = parse_bar([
        *lines([(0.04, "Mount_United"), (0.19, "133-5"), (0.30, "14.1"),
                (0.43, "CRR: 9.39"), (0.84, "TARGET 201 IN (20)")], 0.65),
        *lines([(0.06, "CHETAN BANSAL AXA"), (0.21, "30(19)*"), (0.29, "LOKESH_03"),
                (0.39, "0(0)"), (0.48, "ANURAG AGRAWAL"), (0.62, "0-11(2.1)")], 0.33),
    ])
    assert (bar.runs, bar.wickets, bar.over) == (133, 5, "14.1")
    assert bar.batters[0].striker and bar.batters[0].runs == 30
    assert bar.batters[1].name == "LOKESH_03"
    assert bar.bowler.name == "ANURAG AGRAWAL"

    joined = parse_bar([
        *lines([(0.19, "87-2"), (0.31, "8.1")], 0.65),
        *lines([(0.06, 'GAGAN JADEJA 28(19)"'), (0.26, "SIDDHARTHA. 4(2)"),
                (0.46, "HARISH 0-18(2.1)")], 0.33),
    ])
    assert [(b.name, b.runs, b.balls) for b in joined.batters] == [
        ("GAGAN JADEJA", 28, 19), ("SIDDHARTHA", 4, 2)]
    assert (joined.bowler.name, joined.bowler.overs) == ("HARISH", "2.1")


def test_what_the_reader_actually_returns():
    # A missing bracket, the same figures read twice, and the team glued to the score.
    missing = parse_bar([
        *lines([(0.06, "ANURAG MATHUR 22(14)*"), (0.27, "RACHIT AGARWAL 0(0"), (0.40, "0(0)"),
                (0.50, "ROHIT KAPOOR 0-5(1.1)")], 0.35),
        *lines([(0.19, "162-4"), (0.30, "17.1")], 0.59),
    ])
    assert [(b.name, b.runs, b.balls) for b in missing.batters] == [
        ("ANURAG MATHUR", 22, 14), ("RACHIT AGARWAL", 0, 0)]
    assert missing.batters[0].striker

    repeated = parse_bar([
        *lines([(0.19, "191-4"), (0.30, "19.2")], 0.59),
        *lines([(0.06, "RACHIT AGARWAL"), (0.19, "14(9)*"), (0.26, "ANURAG MATHUR 35(18)"),
                (0.39, "35(18)"), (0.50, "VIJAY C."), (0.57, "0-25(2.2)")], 0.35),
    ])
    assert [(b.name, b.runs, b.balls) for b in repeated.batters] == [
        ("RACHIT AGARWAL", 14, 9), ("ANURAG MATHUR", 35, 18)]
    assert repeated.bowler.name == "VIJAY C"

    glued = parse_bar([
        *lines([(0.04, "Mount_United_Cr...|87-2"), (0.31, "8.1")], 0.59),
    ])
    assert (glued.team, glued.runs, glued.wickets, glued.over) == ("Mount_United_Cr...", 87, 2, "8.1")

    letter = parse_bar([
        *lines([(0.19, "163-4"), (0.30, "17.1")], 0.59),
        *lines([(0.06, "RACHIT AGARWAL 0(O)*"), (0.40, "ANURAG MATHUR 22(14)")], 0.35),
    ])
    assert letter.batters[0].runs == 0 and letter.batters[0].balls == 0 and letter.batters[0].name == "RACHIT AGARWAL"


def test_team_and_score_glued_by_a_space_are_split():
    bar = parse_bar([
        {"text": "Mount_United_Cr... 87-2", "x": 0.04, "y": 0.6},
        {"text": "8.0", "x": 0.3, "y": 0.6},
        {"text": "GAGAN JADEJA", "x": 0.06, "y": 0.36},
        {"text": "28(18)*", "x": 0.17, "y": 0.35},
    ])
    assert (bar.runs, bar.wickets, bar.over) == (87, 2, "8.0")
    assert bar.team == "Mount_United_Cr..."


def test_the_newer_bar_with_a_stroke_in_the_score_and_the_over_in_brackets():
    # 1:40:00 of a match on the newer CricHeroes bar, as each reader returns it.
    bar = parse_bar([
        *lines([(0.11, "MOUNT VILLE XI"), (0.24, "184/8"), (0.37, "(16.2)"), (0.45, "CARAMELLY SMASHERS"),
                (0.77, "C. R.: 11.27 PROJECTED SCORE: 225")], 0.38),
        *lines([(0.04, "Harshit Baveja 0(0)*"), (0.18, "Harish 15(7)"), (0.31, "Deepak sharma 2-37"),
                (0.79, "THIS OVER-")], 0.11),
    ])
    assert (bar.team, bar.runs, bar.wickets, bar.over) == ("MOUNT VILLE XI", 184, 8, "16.2")
    assert [(b.name, b.runs, b.balls, b.striker) for b in bar.batters] == [
        ("Harshit Baveja", 0, 0, True), ("Harish", 15, 7, False)]
    assert (bar.bowler.name, bar.bowler.wickets, bar.bowler.runs, bar.bowler.overs) == ("Deepak sharma", 2, 37, "")

    stroke_lost = parse_bar([
        *lines([(0.11, "MOUNT VILLE XI"), (0.25, "184 8"), (0.37, "(16.2)"), (0.45, "CARAMELLY SMASHERS")], 0.37),
    ])
    assert (stroke_lost.team, stroke_lost.runs, stroke_lost.wickets, stroke_lost.over) == ("MOUNT VILLE XI", 184, 8, "16.2")

    between_balls = parse_bar([
        *lines([(0.07, "CARAMELLY SMASHERS"), (0.24, "135/2"), (0.36, "(12.4)"), (0.44, "MOUNTVILLEXI"),
                (0.70, "C.R.:10.66 R.R.R: 8.73 D64 RUNS IN 44 BALLS"), (0.98, "NE")], 0.33),
        *lines([(0.38, "MATCH BOUNDARIES: FOURS: 36 SIXES: 11 EXTRAS: 0")], 0.09),
    ])
    assert (between_balls.team, between_balls.runs, between_balls.wickets, between_balls.over) == (
        "CARAMELLY SMASHERS", 135, 2, "12.4")
    assert between_balls.batters == [] and between_balls.bowler is None
