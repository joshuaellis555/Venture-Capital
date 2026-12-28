"""The printed names of the v7 cards (Josh, Dec 26): card names, type names and game words as players see them on the
Tabletop Simulator module and the print sheets.

The card file (card_options_v7b.json), the engines, the text game and every experiment keep the old names, so
results and card_tunings stay comparable; these names are applied only where cards are drawn for people.
"""
from __future__ import annotations

import re

# card file name -> printed name
NAMES = {
    # Administration (was Admin)
    'Middleman': 'Management Co.', 'Scout': 'Talent Scout', 'Fence': 'Curator', 'Talent Admin': 'Recruiter',
    # Bank
    'Strongbox': 'Savings Bank', 'Interest Office': 'Investment Mgmt.', 'Savings & Loan': 'Credit Union',
    'Teller Window': 'Savings & Loan',
    # Brokerage
    'Ticker Stand': 'Curb Broker', 'Messenger': 'Dispatch Office', 'Runner': 'Cartage Service',
    'Floor Exchange': 'Pit Broker',
    # untyped starting cards
    'Head Office': 'Corporate Office',
    # Factory (was Mill)
    'Hand Mill': 'Repair Shop', 'Bakery': 'Confectionery', 'Cannery': 'Furniture Shop', 'Gristmill': 'Tool Works',
    'Brewery': 'Craft Brewery', 'Mill Trust': 'Manufacturing Trust',
    # Atelier (was Refinery)
    'Crucible': "Artisan's Shop", 'Smelter': 'Tailor', 'Assay Office': 'Jeweler', 'Kiln': 'Ceramics Studio',
    'Refinery': 'Watchmaker', 'Smelting Trust': 'Fashion House',
    # public spaces
    'Grain Cart': 'Local Manufacturer', "Assayer's Yard": 'Boutique',      # Dec 28 (Josh): was Refinery
    # events
    'Dividend': 'Dividends', 'Harvest': 'Good Harvest', 'Good season': 'New model',
}

# card file type -> printed type
TYPES = {'Admin': 'Administration', 'Mill': 'Factory', 'Refinery': 'Atelier', 'Shop': 'Outlet'}

# the End ability's printed label
END = 'Inc.'


def name(n):
    return NAMES.get(n, n)


def type_name(t):
    return TYPES.get(t, t)


def words(text):
    """Game words in card text: franchise -> incorporate (Franchise, franchised, franchising alike), and the type
    names in their printed form."""
    if not isinstance(text, str) or not text:
        return text

    def fr(m):
        w = m.group(0)
        out = 'incorporat' + {'e': 'e', 'ed': 'ed', 'ing': 'ing', 'es': 'es'}[m.group(1)]
        return out.capitalize() if w[0].isupper() else out
    text = re.sub(r'(?i)\bfranchis(e|ed|ing|es)\b', fr, text)
    for old, new in TYPES.items():
        text = re.sub(rf'\b{old}s?\b', lambda m, new=new: new + ('s' if m.group(0).endswith('s') and
                                                                   not new.endswith('s') else ''), text)
    return text
