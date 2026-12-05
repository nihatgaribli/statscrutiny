from statscrutiny import Status, check_grim, check_grimmer

C, I, A = Status.CONSISTENT, Status.INCONSISTENT, Status.UNASSESSABLE


# --- GRIM -----------------------------------------------------------------------------
def test_grim_brown_heathers_example():
    # Brown & Heathers: n = 28, M = 5.19 is impossible (145/28 = 5.179, 146/28 = 5.214)
    assert check_grim("5.19", 28, integer_data=True).status is I
    assert check_grim("5.18", 28, integer_data=True).status is C
    assert check_grim("5.21", 28, integer_data=True).status is C


def test_grim_truncation_rescue():
    # 146/28 = 5.2142..., truncated to 5.21 and rounded to 5.21; 145/28 = 5.1785... truncates to 5.17
    assert check_grim("5.17", 28, integer_data=True).status is C


def test_grim_multi_item_scale():
    # 3 items, n = 10: granularity 1/30. 2.50 = 75/30 fine; 2.51 needs 75.3/30
    assert check_grim("2.50", 10, items=3, integer_data=True).status is C
    assert check_grim("2.51", 10, items=3, integer_data=True).status is I
    # with only integer granularity (items = 1) 2.51 is still impossible at n = 10
    assert check_grim("2.51", 10, integer_data=True).status is I


def test_grim_planted_error():
    # 52/15 = 3.4667, 53/15 = 3.5333: 3.48 cannot be produced, 3.47 and 3.53 can
    assert check_grim("3.48", 15, integer_data=True).status is I
    assert check_grim("3.47", 15, integer_data=True).status is C
    assert check_grim("3.53", 15, integer_data=True).status is C


def test_grim_boundary_half():
    # 13/8 = 1.625 exactly: prints as 1.62 (half-even) or 1.63 (half-up); both accepted
    assert check_grim("1.62", 8, integer_data=True).status is C
    assert check_grim("1.63", 8, integer_data=True).status is C


def test_grim_negative_change_score():
    assert check_grim("-1.25", 12, integer_data=True).status is C   # -15/12
    assert check_grim("-1.27", 12, integer_data=True).status is I


def test_grim_not_applicable():
    assert check_grim("5.19", 28).status is A                                 # integer data not established
    assert check_grim("5.19", 28, integer_data=True, adjusted=True).status is A
    assert check_grim("5.19", 100, integer_data=True).status is A             # n >= 10^2: uninformative
    assert check_grim("5.2", 28, integer_data=True).status is A               # 1 decimal, n >= 10
    assert check_grim("5.19", "n/a", integer_data=True).status is A
    assert check_grim("5.19", 0, integer_data=True).status is A


# --- GRIMMER ----------------------------------------------------------------------------
def test_grimmer_consistent_real_data():
    # data 1,2,3,4,5 -> mean 3.00, sample SD 1.58 (sqrt(2.5) = 1.5811)
    assert check_grimmer("3.00", "1.58", 5, integer_data=True).status is C


def test_grimmer_parity_violation():
    # n = 5, mean 3.00 -> T = 15 (odd) so Q must be odd. SD 1.50 needs Q in
    # [4*1.495^2 + 45, 4*1.51^2 + 45] = [53.94, 54.12] -> only Q = 54 (even): impossible.
    assert check_grimmer("3.00", "1.50", 5, integer_data=True, sd_denominator="n-1").status is I


def test_grimmer_population_sd_alternative():
    # n = 5, T = 15, Q odd. Sample SD sqrt((Q-45)/4): 1.22, 1.41, 1.58 ...
    # population SD sqrt((Q-45)/5): 1.10, 1.26, 1.41 ...  (Q = 53: data 1,2,4,4,4)
    assert check_grimmer("3.00", "1.26", 5, integer_data=True, sd_denominator="n").status is C
    assert check_grimmer("3.00", "1.26", 5, integer_data=True, sd_denominator="n-1").status is I
    assert check_grimmer("3.00", "1.26", 5, integer_data=True).status is C   # unstated: both accepted
    assert check_grimmer("3.00", "1.41", 5, integer_data=True, sd_denominator="n-1").status is C


def test_grimmer_multi_item():
    # item-mean scores with 2 items: y = 2*score are integers. scores 1.0,1.5,2.0,2.5,3.0
    # mean 2.00, SD sqrt(0.625) = 0.79
    assert check_grimmer("2.00", "0.79", 5, items=2, integer_data=True).status is C


def test_grimmer_not_applicable():
    assert check_grimmer("3.00", "1.58", 5).status is A
    assert check_grimmer("3.00", "1.58", 5, integer_data=True, adjusted=True).status is A
    assert check_grimmer("3.00", "1.58", 1, integer_data=True).status is A
    assert check_grimmer("5.19", "1.00", 28, integer_data=True).status is A   # GRIM already fails


def test_grimmer_negative_sd():
    assert check_grimmer("3.00", "-1.58", 5, integer_data=True).status is I
