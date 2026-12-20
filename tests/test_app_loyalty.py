import importlib.util
import re
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
spec = importlib.util.spec_from_file_location("app_loyalty", SRC / "app_loyalty_suggest.py")
al = importlib.util.module_from_spec(spec)
spec.loader.exec_module(al)


def strong(company):
    b = al.brand_words(company)
    return (re.compile(al.APP_STRONG.pattern.replace("{brand}", b), re.I),
            re.compile(al.LOYALTY_STRONG.pattern.replace("{brand}", b)))


def test_named_app_and_program_are_suggested_y():
    app, loyalty = strong("Panda Express")
    assert al.suggest("Order ahead in the Panda app. Join Panda Rewards today.", app, al.APP_WEAK)[0] == "Y"
    assert al.suggest("Join Panda Rewards today.", loyalty, al.LOYALTY_WEAK)[0] == "Y"
    app, loyalty = strong("McDonald's")
    assert al.suggest("McDonald’s offers the MyMcDonald’s Rewards program.", loyalty, al.LOYALTY_WEAK)[0] == "Y"


def test_boilerplate_is_only_a_question_mark():
    app, loyalty = strong("Hormel Foods")
    assert al.suggest("data hosting for websites, mobile applications and systems.", app, al.APP_WEAK)[0] == "?"
    assert al.suggest("You may participate in loyalty programs.", loyalty, al.LOYALTY_WEAK)[0] == "?"
    assert al.suggest("We sell meat.", app, al.APP_WEAK) == ("N", "")
