from src.location.enum.locationType import LocationType
from src.location import docks
from src.player.player import Player
from src.prompt.prompt import Prompt
from src.stats.stats import Stats
from src.ui.userInterface import UserInterface
from src.world.timeService import TimeService
from src.business import business
from src.business import adventures
from src.business import boats
from src.business import export
from src.housing import housing
from src.npc import villagers
from src.progression import progression
from unittest.mock import MagicMock, patch

import pytest


def createDocks(unlocked=True):
    currentPrompt = Prompt("What would you like to do?")
    player = Player()
    stats = Stats()
    if unlocked:
        # Most of these tests are about what the docks do, not about what a
        # brand new player can see, so start with the whole menu revealed (see
        # src/progression). The staged reveal has its own tests below.
        progression.unlockAll(stats)
    timeService = TimeService(player, stats)
    userInterface = UserInterface(currentPrompt, timeService, player)
    # fish() opens with a one-second "Fishing..." pause on the real front-end;
    # stub it so the tests neither print to the console nor wait it out.
    userInterface.showBusy = MagicMock()
    return docks.Docks(userInterface, currentPrompt, player, stats, timeService)


def dockChooser(label):
    """Pick the docks menu entry with this label, rather than a fixed number.

    Which options are on the menu (and so what each one is numbered) depends on
    how much of the game the player has unlocked, so tests say what they mean."""

    def chooser(descriptor, optionList, unavailableOptions=None):
        for index, option in enumerate(optionList, start=1):
            if option == label or option.startswith(label):
                return str(index)
        raise AssertionError("no %r option in %r" % (label, optionList))

    return chooser


def test_initialization():
    # call
    docksInstance = createDocks()

    # check
    assert docksInstance.userInterface != None
    assert docksInstance.currentPrompt != None
    assert docksInstance.player != None
    assert docksInstance.stats != None
    assert docksInstance.timeService != None
    assert docksInstance.npc != None
    assert docksInstance.npc.name == "Sam the Dock Worker"


def test_run_fish_action():
    # prepare
    docksInstance = createDocks()
    docksInstance.userInterface.showOptions = MagicMock(return_value="1")
    docksInstance.fish = MagicMock()

    # call
    nextLocation = docksInstance.run()

    # check
    docksInstance.fish.assert_called_once()
    assert nextLocation == LocationType.DOCKS


def test_run_go_home_action():
    # prepare
    docksInstance = createDocks()
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Go Home")
    )

    # call
    nextLocation = docksInstance.run()

    # check
    assert nextLocation == LocationType.HOME


def test_run_talk_to_npc_action():
    # prepare
    docksInstance = createDocks()
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Talk to Sam")
    )
    docksInstance.talkToNPC = MagicMock()

    # call
    nextLocation = docksInstance.run()

    # check
    assert nextLocation == LocationType.DOCKS
    docksInstance.talkToNPC.assert_called_once()


def test_talkToNPC():
    # prepare
    docksInstance = createDocks()
    docksInstance.userInterface.showInteractiveDialogue = MagicMock()

    # call
    docksInstance.talkToNPC()

    # check
    docksInstance.userInterface.showInteractiveDialogue.assert_called_once()
    call_args = docksInstance.userInterface.showInteractiveDialogue.call_args[0][0]
    assert call_args.name == "Sam the Dock Worker"
    assert len(call_args.get_dialogue_options()) > 0


def test_npc_business_dialogue_staged_by_boat_ownership():
    # prepare - no boat yet
    docksInstance = createDocks()

    # check
    response = docksInstance._businessDialogue()
    assert "No boat yet" in response


@pytest.mark.parametrize(
    "hired,expected", [(1, "your hand is"), (2, "your 2 hands are")]
)
def test_npc_business_dialogue_crew_ashore_after_last_boat_sold(hired, expected):
    # prepare - selling the last boat leaves her crew hired and on wages, and
    # Manage Fleet still offers Dismiss a Worker, so Sam mustn't offer to find
    # hands for a player who already has them (#284)
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 1)
    for _ in range(hired):
        boats.hireWorker(docksInstance.player)
    boats.sellBoat(docksInstance.player, boat["id"])

    # call
    response = docksInstance._businessDialogue()

    # check
    assert not docksInstance.player.hasBoat
    assert "No boat yet" not in response
    assert "%s still drawing wages ashore" % expected in response
    assert "Manage Fleet" in response


def test_npc_business_dialogue_staged_by_empty_crew():
    # prepare - a boat but no crew hired yet
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)

    # check
    response = docksInstance._businessDialogue()
    assert "hire a crew" in response


def test_npc_business_dialogue_staged_by_tier():
    # prepare - one crewed boat per tier
    responses = {}
    for tier in (1, 2, 3):
        docksInstance = createDocks()
        boats.addBoat(docksInstance.player, tier)
        docksInstance.player.workers = 1
        responses[tier] = docksInstance._businessDialogue()

    # check - each tier gets distinct commentary
    assert len(set(responses.values())) == 3
    assert "Fishing Fleet" in responses[3] or "fleet" in responses[3].lower()


def test_npc_business_dialogue_mentions_business_name():
    # prepare
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.player.workers = 1
    docksInstance.player.businessName = "Salty Dawn Fisheries"

    # check
    assert "Salty Dawn Fisheries" in docksInstance._businessDialogue()


def test_npc_dialogue_response_reflects_business_via_callable():
    # prepare - the NPC's dialogue option resolves through the live callable,
    # not a value frozen at construction time
    docksInstance = createDocks()
    optionIndex = next(
        i
        for i, option in enumerate(docksInstance.npc.get_dialogue_options())
        if option["question"] == "How's my fishing business doing?"
    )
    before = docksInstance.npc.get_dialogue_response(optionIndex)

    # call - buy a boat, then ask again
    boats.addBoat(docksInstance.player, 1)

    # check
    after = docksInstance.npc.get_dialogue_response(optionIndex)
    assert before != after
    assert "No boat yet" in before
    assert "hire a crew" in after


def test_run_go_to_shop_action():
    # prepare
    docksInstance = createDocks()
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Go to Shop")
    )

    # call
    nextLocation = docksInstance.run()

    # check
    assert nextLocation == LocationType.SHOP


def test_run_go_to_tavern_action():
    # prepare
    docksInstance = createDocks()
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Go to Tavern")
    )

    # call
    nextLocation = docksInstance.run()

    # check
    assert nextLocation == LocationType.TAVERN


def test_run_go_to_bank_action():
    # prepare
    docksInstance = createDocks()
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Go to Bank")
    )

    # call
    nextLocation = docksInstance.run()

    # check
    assert nextLocation == LocationType.BANK


def test_fish():
    # prepare
    docksInstance = createDocks()
    # The active UI captures and times the reaction; mock a quick (perfect) one.
    docksInstance.userInterface.timedKeyPress = MagicMock(return_value=0.5)

    with patch("src.location.docks.random.randint", return_value=3):
        docksInstance.timeService.increaseTime = MagicMock(
            return_value={"evicted": False}
        )

        # call
        docksInstance.fish()

        # check - the trip announces itself through the front-end, so every UI
        # shows it rather than only the console seeing a print()
        docksInstance.userInterface.showBusy.assert_called_once()
        assert "Fishing" in docksInstance.userInterface.showBusy.call_args[0][0]
        # Player should catch fish based on success rate
        assert docksInstance.player.fishCount >= 1
        assert docksInstance.stats.totalFishCaught >= 1


def test_run_fish_action_low_energy():
    # prepare
    docksInstance = createDocks()
    docksInstance.player.energy = 5  # Too low to fish
    docksInstance.userInterface.showOptions = MagicMock(return_value="1")

    # call
    nextLocation = docksInstance.run()

    # check
    assert nextLocation == LocationType.DOCKS
    assert (
        docksInstance.currentPrompt.text
        == "You're too tired to fish! Go home and sleep."
    )


def test_fish_too_tired_when_called_directly():
    # prepare - run() checks energy before calling fish(), but fish() repeats
    # the check itself, so a caller that skips run() still can't fish at 0 hours
    docksInstance = createDocks()
    docksInstance.player.energy = 5
    docksInstance.userInterface.timedKeyPress = MagicMock(return_value=0.5)
    docksInstance.timeService.increaseTime = MagicMock(return_value={"evicted": False})

    with patch("src.location.docks.random.randint", return_value=3):
        # call
        docksInstance.fish()

    # check - no cast, no time passed, nothing caught
    assert (
        docksInstance.currentPrompt.text
        == "You're too tired to fish! Go home and sleep."
    )
    docksInstance.userInterface.timedKeyPress.assert_not_called()
    docksInstance.timeService.increaseTime.assert_not_called()
    assert docksInstance.player.energy == 5
    assert docksInstance.player.fishCount == 0


def test_fish_always_lands_at_least_one_fish():
    # prepare - every penalty at once: a slow hook (0.25), a storm (0.5), the
    # midday lull (0.6) and the smallest base roll (1) make int(0.075) == 0
    docksInstance = createDocks()
    docksInstance.timeService.time = 12
    docksInstance.timeService.weather = "stormy"
    docksInstance.userInterface.timedKeyPress = MagicMock(return_value=3.0)

    with patch("src.location.docks.random.randint", side_effect=[3, 1]):
        docksInstance.timeService.increaseTime = MagicMock(
            return_value={"evicted": False}
        )

        # call
        docksInstance.fish()

    # check - rounded up to the one fish the effort is always worth
    assert docksInstance.player.fishCount == 1
    assert docksInstance.stats.totalFishCaught == 1
    assert "over 3 hours!" in docksInstance.currentPrompt.text


def test_fish_says_hour_for_a_one_hour_trip():
    # prepare - the trip roll comes up 1
    docksInstance = createDocks()
    docksInstance.userInterface.timedKeyPress = MagicMock(return_value=0.5)

    with patch("src.location.docks.random.randint", side_effect=[1, 5]):
        docksInstance.timeService.increaseTime = MagicMock(
            return_value={"evicted": False}
        )

        # call
        docksInstance.fish()

    # check
    assert " over 1 hour! " in docksInstance.currentPrompt.text


def test_fish_consumes_energy():
    # prepare
    docksInstance = createDocks()
    docksInstance.player.energy = 100
    docksInstance.userInterface.lotsOfSpace = MagicMock()
    docksInstance.userInterface.divider = MagicMock()
    docksInstance.userInterface.timedKeyPress = MagicMock(return_value=0.5)

    with patch("src.location.docks.random.randint", return_value=3):
        docksInstance.timeService.increaseTime = MagicMock(
            return_value={"evicted": False}
        )

        # call
        docksInstance.fish()

        # check
        assert docksInstance.player.energy == 100 - (
            3 * 10
        )  # Should lose 30 energy (3 hours * 10 per hour)


def test_fish_with_limited_energy():
    # prepare
    docksInstance = createDocks()
    docksInstance.player.energy = 25  # Only enough for 2 hours
    docksInstance.userInterface.lotsOfSpace = MagicMock()
    docksInstance.userInterface.divider = MagicMock()
    docksInstance.userInterface.timedKeyPress = MagicMock(return_value=0.5)

    with patch("src.location.docks.random.randint", return_value=5):
        docksInstance.timeService.increaseTime = MagicMock(
            return_value={"evicted": False}
        )

        # call
        docksInstance.fish()

        # check
        assert docksInstance.player.energy == 5  # Should be 25 - (2 * 10)
        assert (
            docksInstance.timeService.increaseTime.call_count == 2
        )  # Only fished for 2 hours due to energy limit


def test_fish_charges_the_energy_cost_constant_per_hour():
    # prepare
    docksInstance = createDocks()
    docksInstance.player.energy = 100
    docksInstance.userInterface.timedKeyPress = MagicMock(return_value=0.5)
    docksInstance.timeService.increaseTime = MagicMock(return_value={"evicted": False})

    with patch.object(docks, "FISHING_ENERGY_COST", 15), patch(
        "src.location.docks.random.randint", return_value=3
    ):
        # call
        docksInstance.fish()

    # check
    assert docksInstance.player.energy == 100 - 3 * 15


def test_fish_capped_trip_spends_exactly_the_energy_it_was_sized_with():
    # prepare
    docksInstance = createDocks()
    docksInstance.player.energy = 45  # 3 hours at 15 each
    docksInstance.userInterface.timedKeyPress = MagicMock(return_value=0.5)
    docksInstance.timeService.increaseTime = MagicMock(return_value={"evicted": False})

    with patch.object(docks, "FISHING_ENERGY_COST", 15), patch(
        "src.location.docks.random.randint", return_value=5
    ):
        # call
        docksInstance.fish()

    # check
    assert docksInstance.timeService.increaseTime.call_count == 3
    assert docksInstance.player.energy == 0


def test_fish_mentions_eviction_when_a_day_rolls_over_mid_trip():
    # A multi-hour trip can cross a day boundary invisibly; make sure that's
    # still reported in the trip's own message rather than going unnoticed.
    docksInstance = createDocks()
    docksInstance.userInterface.lotsOfSpace = MagicMock()
    docksInstance.userInterface.divider = MagicMock()
    docksInstance.userInterface.timedKeyPress = MagicMock(return_value=0.5)

    with patch("src.location.docks.random.randint", side_effect=[3, 6]):
        # the day rolls over (and evicts) partway through the trip
        docksInstance.timeService.increaseTime = MagicMock(
            side_effect=[
                {"evicted": False},
                {"evicted": True},
                {"evicted": False},
            ]
        )

        # call
        docksInstance.fish()

        # check
        assert housing.EVICTION_MESSAGE in docksInstance.currentPrompt.text


def test_fish_interactive_success():
    # Test that quick reactions result in successful catches
    docksInstance = createDocks()
    docksInstance.userInterface.lotsOfSpace = MagicMock()
    docksInstance.userInterface.divider = MagicMock()
    # Quick reaction => perfect-quality catch.
    docksInstance.userInterface.timedKeyPress = MagicMock(return_value=0.5)

    with patch("src.location.docks.random.randint", side_effect=[3, 6]):
        docksInstance.timeService.increaseTime = MagicMock(
            return_value={"evicted": False}
        )

        # call
        docksInstance.fish()

        # check - with 100% success rate, should get full catch
        assert (
            docksInstance.player.fishCount >= 3
        )  # Should get good catch with all successes
        assert docksInstance.stats.totalFishCaught >= 3


def test_fish_slow_reaction_yields_fewer_than_fast():
    # A slow reaction lands the lowest-quality tier; a fast one lands the best.
    # With identical rolls, slow should yield fewer fish (but still at least 1).
    def make_docks():
        d = createDocks()
        d.userInterface.lotsOfSpace = MagicMock()
        d.userInterface.divider = MagicMock()
        return d

    def fish_with_reaction(reactionTime):
        docksInstance = make_docks()
        docksInstance.userInterface.timedKeyPress = MagicMock(return_value=reactionTime)

        with patch("src.location.docks.random.randint", side_effect=[3, 10]):
            docksInstance.timeService.increaseTime = MagicMock(
                return_value={"evicted": False}
            )
            docksInstance.fish()
        return docksInstance.player.fishCount

    slow = fish_with_reaction(3.0)  # beyond the 2.0s window => poorest tier
    fast = fish_with_reaction(0.5)  # within half the window => perfect tier

    # check - a poor reaction still lands at least one fish, but fewer than a perfect one
    assert slow >= 1
    assert slow < fast


def test_getTimeOfDayModifier_windows():
    # prepare
    docksInstance = createDocks()

    # check - dawn and dusk boost the catch, midday suppresses it, else neutral
    dawnFactor, dawnLabel = docksInstance.getTimeOfDayModifier(6)
    duskFactor, duskLabel = docksInstance.getTimeOfDayModifier(18)
    middayFactor, middayLabel = docksInstance.getTimeOfDayModifier(12)
    nightFactor, nightLabel = docksInstance.getTimeOfDayModifier(2)

    assert dawnFactor > 1.0 and dawnLabel
    assert duskFactor > 1.0 and duskLabel
    assert middayFactor < 1.0 and middayLabel
    assert nightFactor == 1.0 and nightLabel == ""


def test_getWeatherModifier_options():
    # prepare
    docksInstance = createDocks()

    # check - rain boosts the catch, storms suppress it, clear is neutral
    rainyFactor, rainyLabel = docksInstance.getWeatherModifier("rainy")
    stormyFactor, stormyLabel = docksInstance.getWeatherModifier("stormy")
    clearFactor, clearLabel = docksInstance.getWeatherModifier("clear")

    assert rainyFactor > 1.0 and rainyLabel
    assert stormyFactor < 1.0 and stormyLabel
    assert clearFactor == 1.0 and clearLabel == ""


def test_fish_applies_weather_modifier():
    # prepare - fish in a storm (penalty) vs rain (bonus) with identical rolls
    def make_docks_in(weather):
        d = createDocks()
        d.userInterface.lotsOfSpace = MagicMock()
        d.userInterface.divider = MagicMock()
        d.timeService.weather = weather
        return d

    results = {}
    for weather in ("stormy", "rainy"):
        docksInstance = make_docks_in(weather)
        docksInstance.userInterface.timedKeyPress = MagicMock(return_value=0.5)
        with patch(
            "src.location.docks.random.randint", side_effect=[5, 10]
        ):  # 5 hours, baseFish 10
            docksInstance.timeService.increaseTime = MagicMock(
                return_value={"evicted": False}
            )
            docksInstance.fish()
        results[weather] = docksInstance.player.fishCount

    # check - the storm penalty yields fewer fish than the rain bonus
    assert results["stormy"] < results["rainy"]


def test_fish_mentions_weather_label():
    # prepare
    docksInstance = createDocks()
    docksInstance.userInterface.lotsOfSpace = MagicMock()
    docksInstance.userInterface.divider = MagicMock()
    docksInstance.userInterface.timedKeyPress = MagicMock(return_value=0.5)
    docksInstance.timeService.weather = "rainy"

    with patch("src.location.docks.random.randint", side_effect=[3, 6]):
        docksInstance.timeService.increaseTime = MagicMock(
            return_value={"evicted": False}
        )

        # call
        docksInstance.fish()

    # check
    assert "rain" in docksInstance.currentPrompt.text.lower()


def test_run_descriptor_mentions_current_weather():
    # prepare
    docksInstance = createDocks()
    docksInstance.timeService.weather = "stormy"
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Go Home")
    )

    # call
    docksInstance.run()

    # check
    descriptor = docksInstance.userInterface.showOptions.call_args[0][0]
    assert "Storm" in descriptor


def test_run_descriptor_names_the_business_once_she_has_a_boat():
    # prepare - a named business with a boat at the quay
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.player.businessName = "Kell & Daughters"
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Go Home")
    )

    # call
    docksInstance.run()

    # check - the business greets the player instead of the salty air
    descriptor = docksInstance.userInterface.showOptions.call_args[0][0]
    assert descriptor.startswith("Kell & Daughters is docked and ready for the day.")
    assert "Salty" not in descriptor


def test_fish_applies_time_of_day_modifier():
    # prepare - fish at midday (penalty) vs dawn (bonus) with identical rolls
    def make_docks_at(hour):
        d = createDocks()
        d.userInterface.lotsOfSpace = MagicMock()
        d.userInterface.divider = MagicMock()
        d.timeService.time = hour
        return d

    results = {}
    for label, hour in (("midday", 12), ("dawn", 6)):
        docksInstance = make_docks_at(hour)
        docksInstance.userInterface.timedKeyPress = MagicMock(return_value=0.5)
        with patch(
            "src.location.docks.random.randint", side_effect=[5, 10]
        ):  # 5 hours, baseFish 10
            docksInstance.timeService.increaseTime = MagicMock(
                return_value={"evicted": False}
            )
            docksInstance.fish()
        results[label] = docksInstance.player.fishCount

    # check - the midday penalty yields fewer fish than the dawn bonus
    assert results["midday"] < results["dawn"]


def test_fish_higher_rod_widens_reaction_window():
    # prepare - a 2.5s reaction is "too slow" at rod level 1 (2.0s window) but
    # within the window at a high rod level, so it should catch more fish.
    def make_docks_with_rod(rodLevel):
        d = createDocks()
        d.userInterface.lotsOfSpace = MagicMock()
        d.userInterface.divider = MagicMock()
        d.player.rodLevel = rodLevel
        return d

    results = {}
    for label, rod in (("lowRod", 1), ("highRod", 5)):
        docksInstance = make_docks_with_rod(rod)
        # A 2.5s reaction is too slow at rod level 1 but within a high rod's window.
        docksInstance.userInterface.timedKeyPress = MagicMock(return_value=2.5)
        with patch("src.location.docks.random.randint", side_effect=[5, 10]):
            docksInstance.timeService.increaseTime = MagicMock(
                return_value={"evicted": False}
            )
            docksInstance.fish()
        results[label] = docksInstance.player.fishCount

    # check - the wider window of the better rod lands more catches
    assert results["highRod"] > results["lowRod"]


def test_run_manage_fleet_action():
    # prepare
    docksInstance = createDocks()
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Manage Fleet")
    )
    docksInstance.manageFleet = MagicMock()

    # call
    nextLocation = docksInstance.run()

    # check
    assert nextLocation == LocationType.DOCKS
    docksInstance.manageFleet.assert_called_once()


def fleetMenu(docksInstance):
    """The option labels manageFleet last showed, so a test can assert on what
    the player was actually offered rather than on a hardcoded position."""
    return docksInstance.userInterface.showOptions.call_args[0][1]


def fleetChooser(*wanted):
    """A showOptions stand-in that drives a menu by label instead of position.

    Each argument is a prefix of the option to pick from whatever menu is
    showing next; once they run out it picks Back (always the last entry). The
    fleet menus grow and shrink with game state, so choosing by label keeps
    these tests from breaking every time an option is added."""
    remaining = list(wanted)

    def choose(descriptor, options, unavailableOptions=None):
        if remaining:
            prefix = remaining.pop(0)
            for index, option in enumerate(options, start=1):
                if option.startswith(prefix):
                    return str(index)
        return str(len(options))

    return choose


def test_manageFleet_buy_boat():
    # prepare - no fleet, money for a Rowboat; "1" = Buy, "" = keep the default
    # name, then Back
    docksInstance = createDocks()
    docksInstance.player.money = business.tierInfo(1)["cost"]
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Buy a")
    )
    docksInstance.userInterface.promptForText = MagicMock(return_value="")

    # call
    docksInstance.manageFleet()

    # check - one boat in the fleet, fishing by default, and it cost money
    assert len(docksInstance.player.boats) == 1
    assert docksInstance.player.boats[0]["role"] == boats.ROLE_FISHING
    assert docksInstance.player.money == 0
    assert docksInstance.stats.boatsOwned == 1


def test_manageFleet_buy_boat_names_her():
    # prepare
    docksInstance = createDocks()
    docksInstance.player.money = business.tierInfo(1)["cost"]
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Buy a")
    )
    docksInstance.userInterface.promptForText = MagicMock(return_value="Marauder")

    # call
    docksInstance.manageFleet()

    # check
    assert docksInstance.player.boats[0]["name"] == "Marauder"


def test_manageFleet_buy_boat_insufficient_funds():
    # prepare
    docksInstance = createDocks()
    docksInstance.player.money = 0

    # call - the action directly, since leaving the fleet menu resets the prompt
    docksInstance._buyBoat()

    # check - no boat, and the message says what it costs and what they have
    assert docksInstance.player.boats == []
    assert "$%d" % business.tierInfo(1)["cost"] in docksInstance.currentPrompt.text
    assert "$0.00" in docksInstance.currentPrompt.text


def test_manageFleet_hire_puts_the_villager_straight_to_work():
    # prepare - a boat with berths free; "2" = Hire, "1" = first villager
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Hire a Villager", villagers.VILLAGERS[0]["name"])
    )

    # call
    docksInstance.manageFleet()

    # check - hired onto the roster AND aboard, so they actually earn
    name = villagers.VILLAGERS[0]["name"]
    assert docksInstance.player.hiredWorkers == [name]
    assert docksInstance.player.boats[0]["crew"] == [name]
    assert docksInstance.stats.totalWorkersHired == 1


def test_hireVillager_names_the_boat_the_new_hand_went_aboard():
    # prepare - the first boat is full, so the hire lands on the second
    docksInstance = createDocks()
    first = boats.addBoat(docksInstance.player, 1, name="Salty Dawn")
    boats.addBoat(docksInstance.player, 1, name="Marauder")
    for _ in range(boats.maxCrew(first)):
        boats.hireWorker(docksInstance.player)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Marta Kell")
    )

    # call
    docksInstance._hireVillager()

    # check - already at work, so the player isn't told to assign them
    assert docksInstance.currentPrompt.text == (
        "You hired Marta Kell, who went straight aboard Marauder. Use Assign "
        "Crew to a Boat to move them."
    )


def test_hireVillager_without_a_free_berth_says_to_assign_them():
    # prepare - a save with more hands aboard than it has on the payroll
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 1)
    boat["hands"] = boats.maxCrew(boat)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Marta Kell")
    )

    # call
    docksInstance._hireVillager()

    # check - hired, but nowhere to put them yet
    assert docksInstance.player.hiredWorkers == ["Marta Kell"]
    assert "Assign them to a boat" in docksInstance.currentPrompt.text


def test_manageFleet_hire_capacity_is_the_whole_fleet():
    # prepare - two Rowboats, so the cap is both boats' berths together
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    boats.addBoat(docksInstance.player, 1)
    berths = business.tierInfo(1)["maxWorkers"] * 2
    for villager in villagers.VILLAGERS[:berths]:
        assert boats.hireWorker(docksInstance.player, villager["name"]) is True

    # check - full at the fleet's capacity, not one boat's
    assert docksInstance.player.workers == berths
    assert boats.hireWorker(docksInstance.player, "Bastian Roe") is False


def test_manageFleet_dismiss_named_worker():
    # prepare - two villagers aboard; "3" = Dismiss, "1" = the first of them
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    boats.hireWorker(docksInstance.player, "Owen Brackish")
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Dismiss a Worker", "Marta Kell")
    )

    # call
    docksInstance.manageFleet()

    # check - gone from the roster and off the boat
    assert docksInstance.player.hiredWorkers == ["Owen Brackish"]
    assert docksInstance.player.boats[0]["crew"] == ["Owen Brackish"]
    assert docksInstance.player.workers == 1


def test_manageFleet_assign_crew_between_boats():
    # prepare - a hand on the first boat, and a second boat with room
    docksInstance = createDocks()
    first = boats.addBoat(docksInstance.player, 1, name="Salty Dawn")
    second = boats.addBoat(docksInstance.player, 1, boats.ROLE_PIRACY, "Marauder")
    boats.hireWorker(docksInstance.player, "Marta Kell")
    assert first["crew"] == ["Marta Kell"]

    # call - Assign (4) -> Salty Dawn (1) -> take Marta off (1) -> Back (2)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Assign Crew", "Salty Dawn", "Take Marta Kell off")
    )
    docksInstance.manageFleet()

    # check - she's ashore, still hired, and available for the other boat
    assert first["crew"] == []
    assert second["crew"] == []
    assert boats.unassignedNames(docksInstance.player) == ["Marta Kell"]


def test_manageFleet_change_role():
    # prepare - one fishing boat; "4" = Change a Boat's Role with no crew hired
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 2)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Change a Boat's Role", "Unnamed", "Piracy")
    )

    # call
    docksInstance.manageFleet()

    # check - dedicated to piracy, which is third in ROLE_ORDER
    assert docksInstance.player.boats[0]["role"] == boats.ROLE_PIRACY


def test_manageFleet_sell_boat_returns_her_crew_to_the_payroll():
    # prepare - a Trawler with a hand aboard
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 2)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    docksInstance.player.money = 0
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Unnamed")
    )

    # call
    docksInstance._sellBoat()

    # check - paid out, boat gone, crew ashore but still hired and warned about
    assert docksInstance.player.money == business.tierInfo(2)["resaleValue"]
    assert docksInstance.player.boats == []
    assert docksInstance.player.hiredWorkers == ["Marta Kell"]
    assert "still on the payroll" in docksInstance.currentPrompt.text


@pytest.mark.parametrize(
    "named, unnamed, expected",
    [
        ([], 1, " 1 unnamed hand came ashore"),
        ([], 2, " 2 unnamed hands came ashore"),
        (["Marta Kell"], 1, " Marta Kell and 1 unnamed hand came ashore"),
    ],
)
def test_sellBoat_counts_unnamed_hands_coming_ashore(named, unnamed, expected):
    # prepare - a Trawler worked by unnamed hands from an older save
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 2)
    for name in named:
        boats.hireWorker(docksInstance.player, name)
    for _ in range(unnamed):
        boats.hireWorker(docksInstance.player)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Unnamed")
    )

    # call
    docksInstance._sellBoat()

    # check - they're still hired, and the player is told so
    assert docksInstance.player.workers == len(named) + unnamed
    assert expected in docksInstance.currentPrompt.text
    assert "still on the payroll" in docksInstance.currentPrompt.text


def test_manageFleet_dismiss_crew_left_ashore_by_selling_the_last_boat():
    # prepare - the only boat sold out from under her crew
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    boats.sellBoat(docksInstance.player, boat["id"])
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Dismiss a Worker", "Marta Kell")
    )

    # call
    docksInstance.manageFleet()

    # check - still reachable with no fleet, so wages can be stopped
    assert docksInstance.player.hiredWorkers == []
    assert docksInstance.player.workers == 0


def test_manageFleet_with_no_boats_and_no_crew_offers_no_dismiss():
    # prepare
    docksInstance = createDocks()
    docksInstance.userInterface.showOptions = MagicMock(return_value="2")

    # call
    docksInstance.manageFleet()

    # check - just buying a boat and leaving
    options = docksInstance.userInterface.showOptions.call_args[0][1]
    assert options == ["Buy a Rowboat ($%d)" % business.tierInfo(1)["cost"], "Back"]


def test_manageFleet_sell_boat_from_the_menu():
    # prepare - one Trawler and nobody aboard
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 2)
    docksInstance.player.money = 0
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Sell a Boat", "Unnamed")
    )

    # call
    docksInstance.manageFleet()

    # check - the menu entry reaches the sale (Back then resets the prompt)
    assert docksInstance.player.boats == []
    assert docksInstance.player.money == business.tierInfo(2)["resaleValue"]


def test_manageFleet_upgrade_boat_back_out_changes_nothing():
    # prepare - enough for the upgrade, but the player backs out of the picker
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.player.money = business.tierInfo(2)["cost"]
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Upgrade a Boat")
    )

    # call
    docksInstance.manageFleet()

    # check
    assert docksInstance.player.boats[0]["tier"] == 1
    assert docksInstance.player.money == business.tierInfo(2)["cost"]


def test_manageFleet_upgrade_boat():
    # prepare - a Rowboat and enough for a Trawler
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.player.money = business.tierInfo(2)["cost"]
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Upgrade a Boat", "Unnamed")
    )

    # call
    docksInstance.manageFleet()

    # check
    assert docksInstance.player.boats[0]["tier"] == 2
    assert docksInstance.player.money == 0


def test_manageFleet_upgrade_boat_insufficient_funds():
    # prepare
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.player.money = 0
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Upgrade a Boat", "Unnamed")
    )

    # call
    docksInstance.manageFleet()

    # check
    assert docksInstance.player.boats[0]["tier"] == 1


def test_manageFleet_upgrade_unavailable_at_max_tier():
    # prepare - every boat already at the top of the ladder
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, len(business.BOAT_TIERS))
    docksInstance.userInterface.showOptions = MagicMock(side_effect=fleetChooser())

    # call - the menu is rendered once, then Back
    docksInstance.manageFleet()

    # check
    assert "Upgrade a Boat" not in fleetMenu(docksInstance)


def test_manageFleet_repair_only_offered_when_something_is_damaged():
    # prepare - a sound fleet
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 1)
    docksInstance.userInterface.showOptions = MagicMock(side_effect=fleetChooser())
    docksInstance.manageFleet()

    # check
    assert "Repair a Boat" not in fleetMenu(docksInstance)

    # prepare - knock her about
    boats.damageBoat(boat, 40)
    docksInstance.userInterface.showOptions = MagicMock(side_effect=fleetChooser())
    docksInstance.manageFleet()

    # check
    assert "Repair a Boat" in fleetMenu(docksInstance)


def test_manageFleet_repair_boat():
    # prepare - a damaged boat and the money to fix her
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 1)
    boats.damageBoat(boat, 40)
    cost = boats.repairCost(boat)
    docksInstance.player.money = cost
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Repair a Boat", "Unnamed")
    )

    # call
    docksInstance.manageFleet()

    # check
    assert boat["damage"] == 0
    assert docksInstance.player.money == 0


def test_manageFleet_repair_refused_when_too_poor():
    # prepare
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 1)
    boats.damageBoat(boat, 40)
    docksInstance.player.money = 1
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Unnamed")
    )

    # call
    docksInstance._repairBoat()

    # check - still damaged, and told what it would cost
    assert boat["damage"] == 40
    assert "$%d" % boats.repairCost(boat) in docksInstance.currentPrompt.text


def test_manageFleet_rename_business():
    # prepare
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Rename Business")
    )
    docksInstance.userInterface.promptForText = MagicMock(
        return_value="Salty Dawn Fisheries"
    )

    # call
    docksInstance.manageFleet()

    # check
    assert docksInstance.player.businessName == "Salty Dawn Fisheries"


def test_manageFleet_rename_business_blank_keeps_previous_name():
    # prepare
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.player.businessName = "Salty Dawn Fisheries"
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Rename Business")
    )
    docksInstance.userInterface.promptForText = MagicMock(return_value="   ")

    # call
    docksInstance.manageFleet()

    # check
    assert docksInstance.player.businessName == "Salty Dawn Fisheries"


def test_manageFleet_rename_boat():
    # prepare
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Rename a Boat", "Unnamed")
    )
    docksInstance.userInterface.promptForText = MagicMock(return_value="Marauder")

    # call
    docksInstance.manageFleet()

    # check
    assert docksInstance.player.boats[0]["name"] == "Marauder"


def test_run_talk_to_crew_option_appears_once_hired():
    # prepare - no crew yet
    docksInstance = createDocks()
    docksInstance.userInterface.showOptions = MagicMock(return_value="1")
    docksInstance.player.energy = 0

    # call
    docksInstance.run()

    # check - nobody to talk to, so the option is absent
    assert (
        "Talk to Your Crew"
        not in docksInstance.userInterface.showOptions.call_args[0][1]
    )

    # prepare - hire someone
    boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")

    # call
    docksInstance.run()

    # check - the option is now on the docks menu
    assert (
        "Talk to Your Crew" in docksInstance.userInterface.showOptions.call_args[0][1]
    )


def test_run_talk_to_crew_action():
    # prepare
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Talk to Your Crew")
    )
    docksInstance.talkToCrew = MagicMock()

    # call
    result = docksInstance.run()

    # check
    docksInstance.talkToCrew.assert_called_once()
    assert result == LocationType.DOCKS


def test_talkToCrew_opens_the_chosen_crew_member():
    # prepare - two hands aboard; pick the second, then back out
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    boats.hireWorker(docksInstance.player, "Owen Brackish")
    docksInstance.userInterface.showOptions = MagicMock(side_effect=["2", "3"])
    docksInstance.userInterface.showInteractiveDialogue = MagicMock()

    # call
    docksInstance.talkToCrew()

    # check
    docksInstance.userInterface.showInteractiveDialogue.assert_called_once()
    npc = docksInstance.userInterface.showInteractiveDialogue.call_args[0][0]
    assert npc.name == "Owen Brackish"
    assert docksInstance.currentPrompt.text == "What would you like to do?"


def test_talkToCrew_back_talks_to_nobody():
    # prepare - one hand aboard, so "2" is Back
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    docksInstance.userInterface.showOptions = MagicMock(return_value="2")
    docksInstance.userInterface.showInteractiveDialogue = MagicMock()

    # call
    docksInstance.talkToCrew()

    # check
    docksInstance.userInterface.showInteractiveDialogue.assert_not_called()


def test_sam_crew_question_is_locked_until_someone_is_hired():
    # prepare
    docksInstance = createDocks()

    # call
    questions = [
        option["question"] for option in docksInstance.npc.get_dialogue_options()
    ]

    # check
    assert "What do you make of the crew I hired?" not in questions

    # prepare - hire a villager
    boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")

    # call
    options = docksInstance.npc.get_dialogue_options()
    questions = [option["question"] for option in options]

    # check - Sam now has something to say, and names the hand and their work
    assert "What do you make of the crew I hired?" in questions
    index = questions.index("What do you make of the crew I hired?")
    response = docksInstance.npc.get_dialogue_response(index)
    assert "Marta Kell" in response
    assert villagers.getVillager("Marta Kell")["specialty"] in response


def test_sam_crew_question_mentions_unnamed_hands():
    # prepare - one named villager plus two hands from a legacy save
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.player.workers = 2
    boats.hireWorker(docksInstance.player, "Marta Kell")

    # call
    response = docksInstance._crewDialogue()

    # check
    assert "Marta Kell" in response
    assert "2 hands besides, whose names I never did catch" in response


def test_sam_crew_question_speaks_of_one_unnamed_hand_in_the_singular():
    # prepare - one named villager plus one hand from a legacy save
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.player.workers = 1
    boats.hireWorker(docksInstance.player, "Marta Kell")

    # call
    response = docksInstance._crewDialogue()

    # check
    assert "1 hand besides, whose name I never did catch" in response


def test_sam_crew_question_speaks_of_a_single_hire_in_the_singular():
    # prepare
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")

    # call
    response = docksInstance._crewDialogue()

    # check
    assert "I've known that one since" in response
    assert "every one of 'em" not in response


def test_sam_crew_question_keeps_the_singular_beside_unnamed_hands():
    # prepare - one named villager plus two hands: Sam only knows the one
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.player.workers = 2
    boats.hireWorker(docksInstance.player, "Marta Kell")

    # call
    response = docksInstance._crewDialogue()

    # check
    assert "I've known that one since" in response


def test_sam_crew_question_speaks_of_several_hires_in_the_plural():
    # prepare
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    boats.hireWorker(docksInstance.player, "Owen Brackish")

    # call
    response = docksInstance._crewDialogue()

    # check
    assert "I've known every one of 'em since" in response


def test_talkToCrew_prompt_has_the_crew_at_work_on_a_boat():
    # prepare - one hand aboard, so "2" is Back
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    docksInstance.userInterface.showOptions = MagicMock(return_value="2")

    # call
    docksInstance.talkToCrew()

    # check
    prompt = docksInstance.userInterface.showOptions.call_args[0][0]
    assert "working the boat" in prompt


def test_talkToCrew_prompt_has_the_crew_ashore_after_the_last_boat_is_sold():
    # prepare - the hand stays on the payroll with no boat to work
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    boats.sellBoat(docksInstance.player, boat["id"])
    docksInstance.userInterface.showOptions = MagicMock(return_value="2")

    # call
    docksInstance.talkToCrew()

    # check
    prompt = docksInstance.userInterface.showOptions.call_args[0][0]
    assert "ashore" in prompt
    assert "working the boat" not in prompt


def test_fleetStatus_lists_every_boat_and_who_is_on_her():
    # prepare
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    boats.hireWorker(docksInstance.player, "Owen Brackish")

    # call
    status = docksInstance._fleetStatus()

    # check - the boat, her role, and her crew are all on the screen
    assert "Fishing" in status
    assert "crew 2/" in status
    assert "Marta Kell" in docksInstance.player.boats[0]["crew"]
    assert "Owen Brackish" in docksInstance.player.boats[0]["crew"]


def test_hireVillager_with_nobody_left_to_hire():
    # prepare - the whole roster is already aboard
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.player.hiredWorkers = [v["name"] for v in villagers.VILLAGERS]
    docksInstance.player.workers = len(villagers.VILLAGERS)
    docksInstance.userInterface.showOptions = MagicMock()

    # call
    docksInstance._hireVillager()

    # check - the player is told why, rather than shown an empty menu
    docksInstance.userInterface.showOptions.assert_not_called()
    assert "looking for a berth" in docksInstance.currentPrompt.text


def test_sam_crew_dialogue_handles_a_name_off_the_roster():
    # prepare - a crew member whose name isn't in the villager roster, as a
    # hand carried over from an older save could be
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.player.workers = 1
    docksInstance.player.hiredWorkers = ["Some Old Hand"]

    # call
    response = docksInstance._crewDialogue()

    # check - they're still named, just without a specialty to describe
    assert "Some Old Hand" in response


def test_hireVillager_refuses_when_every_berth_is_taken():
    # prepare - a legacy save whose unnamed hands fill the Rowboat, so the
    # roster still has names free but the boat has no room
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.player.workers = business.tierInfo(1)["maxWorkers"]
    docksInstance.userInterface.showOptions = MagicMock(return_value="1")

    # call
    docksInstance._hireVillager()

    # check - nobody is added past the boat's capacity
    assert docksInstance.player.workers == business.tierInfo(1)["maxWorkers"]
    assert docksInstance.player.hiredWorkers == []
    assert "no free berth in the fleet" in docksInstance.currentPrompt.text


def test_dismissWorker_back_dismisses_nobody():
    # prepare - one named hand aboard, so "2" is Back
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    docksInstance.userInterface.showOptions = MagicMock(return_value="2")

    # call
    docksInstance._dismissWorker()

    # check
    assert docksInstance.player.workers == 1
    assert docksInstance.player.hiredWorkers == ["Marta Kell"]


def test_dismissWorker_lets_an_unnamed_hand_go():
    # prepare - a named villager plus an unnamed hand from an older save, both
    # aboard the same boat
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 1, name="Salty Dawn")
    boats.hireWorker(docksInstance.player, "Marta Kell")
    docksInstance.player.workers += 1
    boat["hands"] = 1
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("An unnamed deckhand")
    )

    # call
    docksInstance._dismissWorker()

    # check - the unnamed hand goes, ashore and off the payroll; Marta stays
    assert docksInstance.player.workers == 1
    assert docksInstance.player.hiredWorkers == ["Marta Kell"]
    assert boat["crew"] == ["Marta Kell"]
    assert boat["hands"] == 0
    assert docksInstance.currentPrompt.text == "You let an unnamed deckhand go."


def test_assignCrew_puts_an_unassigned_villager_aboard():
    # prepare - Marta is hired but ashore, and Marauder has berths free
    docksInstance = createDocks()
    first = boats.addBoat(docksInstance.player, 1, name="Salty Dawn")
    second = boats.addBoat(docksInstance.player, 1, name="Marauder")
    boats.hireWorker(docksInstance.player, "Marta Kell")
    boats.unassignCrew(docksInstance.player, first["id"], "Marta Kell")
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Marauder", "Put Marta Kell aboard")
    )

    # call
    docksInstance._assignCrew()

    # check
    assert second["crew"] == ["Marta Kell"]
    assert boats.unassignedNames(docksInstance.player) == []
    assert docksInstance.currentPrompt.text == "Marta Kell joined Marauder."


def test_assignCrew_puts_an_unnamed_hand_aboard():
    # prepare - an older save's unnamed hand, hired but on no boat
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 1, name="Salty Dawn")
    docksInstance.player.workers = 1
    assert boats.unassignedHands(docksInstance.player) == 1
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Salty Dawn", "Put an unnamed hand aboard")
    )

    # call
    docksInstance._assignCrew()

    # check
    assert boat["hands"] == 1
    assert boats.unassignedHands(docksInstance.player) == 0
    assert docksInstance.currentPrompt.text == "A hand joined Salty Dawn."


def test_assignCrew_takes_an_unnamed_hand_ashore():
    # prepare - an older save's unnamed hand already aboard
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 1, name="Salty Dawn")
    docksInstance.player.workers = 1
    boat["hands"] = 1
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Salty Dawn", "Take an unnamed hand off")
    )

    # call
    docksInstance._assignCrew()

    # check - ashore, but still hired
    assert boat["hands"] == 0
    assert docksInstance.player.workers == 1
    assert boats.unassignedHands(docksInstance.player) == 1
    assert docksInstance.currentPrompt.text == "A hand came ashore off Salty Dawn."


def test_assignCrew_offers_nobody_aboard_a_full_boat():
    # prepare - every berth taken, with one more villager waiting ashore
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 1, name="Salty Dawn")
    for villager in villagers.VILLAGERS[: boats.maxCrew(boat)]:
        boats.hireWorker(docksInstance.player, villager["name"])
    docksInstance.player.hiredWorkers.append("Some Old Hand")
    docksInstance.player.workers += 1
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Salty Dawn")
    )

    # call - pick the boat, then Back out of the crew menu
    docksInstance._assignCrew()

    # check - only "Take ... off" entries and Back, and the reason is shown
    descriptor, options = docksInstance.userInterface.showOptions.call_args[0][:2]
    assert "Her berths are full." in descriptor
    assert not [option for option in options if option.startswith("Put")]
    assert len(options) == boats.maxCrew(boat) + 1
    assert boat["crew"] == [
        v["name"] for v in villagers.VILLAGERS[: boats.maxCrew(boat)]
    ]


def test_pickBoat_with_no_boats_asks_nothing():
    # prepare - no fleet at all
    docksInstance = createDocks()
    docksInstance.userInterface.showOptions = MagicMock()

    # call
    boat = docksInstance._pickBoat("Which boat?")

    # check
    assert boat is None
    docksInstance.userInterface.showOptions.assert_not_called()


def test_fleet_actions_back_out_of_the_boat_chooser():
    # prepare - one boat with a hand aboard; every chooser picks Back
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 2, name="Salty Dawn")
    boats.hireWorker(docksInstance.player, "Marta Kell")
    docksInstance.player.money = 0
    docksInstance.userInterface.showOptions = MagicMock(side_effect=fleetChooser())
    docksInstance.userInterface.promptForText = MagicMock(return_value="Marauder")

    # call
    docksInstance._changeRole()
    docksInstance._assignCrew()
    docksInstance._renameBoat()
    docksInstance._sellBoat()

    # check - each asked which boat, then left everything as it was
    assert docksInstance.userInterface.showOptions.call_count == 4
    docksInstance.userInterface.promptForText.assert_not_called()
    assert docksInstance.player.boats == [boat]
    assert boat["name"] == "Salty Dawn"
    assert boat["role"] == boats.ROLE_FISHING
    assert boat["crew"] == ["Marta Kell"]
    assert docksInstance.player.money == 0
    assert docksInstance.currentPrompt.text == "What would you like to do?"


def test_changeRole_back_keeps_the_current_role():
    # prepare - pick the boat, then Back out of the role menu
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 2, name="Salty Dawn")
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=fleetChooser("Salty Dawn")
    )

    # call
    docksInstance._changeRole()

    # check - the role menu was shown, marking her current role, and nothing changed
    options = docksInstance.userInterface.showOptions.call_args[0][1]
    assert options[-1] == "Back"
    assert [option for option in options if option.endswith("(current)")] == [
        options[boats.ROLE_ORDER.index(boats.ROLE_FISHING)]
    ]
    assert boat["role"] == boats.ROLE_FISHING
    assert docksInstance.currentPrompt.text == "What would you like to do?"


def test_hireVillager_back_hires_nobody():
    # prepare - a boat with berths free, then Back out of the villager list
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    docksInstance.userInterface.showOptions = MagicMock(side_effect=fleetChooser())

    # call
    docksInstance._hireVillager()

    # check
    assert docksInstance.player.workers == 0
    assert docksInstance.player.hiredWorkers == []
    assert docksInstance.stats.totalWorkersHired == 0
    assert docksInstance.currentPrompt.text == "What would you like to do?"


def createExportingDocks(tier=2, money=1000, fishCount=100):
    """Docks with a boat big enough to export and a hold worth shipping."""
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, tier)
    docksInstance.player.money = money
    if fishCount:
        docksInstance.player.addFish("Bass", fishCount)
    return docksInstance


def test_run_export_option_appears_only_with_a_big_enough_boat():
    # prepare - a Rowboat, which can't make the crossing
    docksInstance = createExportingDocks(tier=1)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Go Home")
    )

    # call
    docksInstance.run()

    # check
    options = docksInstance.userInterface.showOptions.call_args[0][1]
    assert "Export Fish to Other Villages" not in options

    # prepare - upgrade to a Trawler
    boats.addBoat(docksInstance.player, 2)

    # call
    docksInstance.run()

    # check
    options = docksInstance.userInterface.showOptions.call_args[0][1]
    assert "Export Fish to Other Villages" in options


def test_run_export_action():
    # prepare
    docksInstance = createExportingDocks()
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Export Fish to Other Villages")
    )
    docksInstance.exportFish = MagicMock()

    # call
    result = docksInstance.run()

    # check
    docksInstance.exportFish.assert_called_once()
    assert result == LocationType.DOCKS


def test_run_menu_positions_hold_when_both_extras_are_present():
    # prepare - a crew to talk to *and* a boat that can export, so both
    # conditional entries are on the menu at once
    docksInstance = createExportingDocks()
    boats.hireWorker(docksInstance.player, "Marta Kell")
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Export Fish to Other Villages")
    )
    docksInstance.exportFish = MagicMock()
    docksInstance.talkToCrew = MagicMock()

    # call
    docksInstance.run()

    # check - export sits after the crew entry, and each action still lines up
    # with its own option rather than the one beside it
    options = docksInstance.userInterface.showOptions.call_args[0][1]
    assert (
        options.index("Export Fish to Other Villages")
        == options.index("Talk to Your Crew") + 1
    )
    docksInstance.exportFish.assert_called_once()
    docksInstance.talkToCrew.assert_not_called()


def test_run_crew_action_still_fires_without_the_export_entry():
    # prepare - a crew but only a Rowboat, so "8" must still mean the crew
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 1)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Talk to Your Crew")
    )
    docksInstance.talkToCrew = MagicMock()

    # call
    docksInstance.run()

    # check
    docksInstance.talkToCrew.assert_called_once()


def test_exportFish_ships_to_the_chosen_market():
    # prepare - pick the first market
    docksInstance = createExportingDocks()
    docksInstance.userInterface.showOptions = MagicMock(return_value="1")
    startingDay = docksInstance.timeService.day

    # call
    docksInstance.exportFish()

    # check - the hold sold and the round trip cost a day
    market = export.EXPORT_MARKETS[0]
    assert docksInstance.player.fishCount == 0
    assert docksInstance.timeService.day == startingDay + 1
    assert docksInstance.stats.totalFishExported == 100
    assert market["name"] in docksInstance.currentPrompt.text


def test_exportFish_reports_fish_left_in_the_hold():
    # prepare - more fish than a Trawler can carry in one run
    capacity = business.tierInfo(2)["exportCapacity"]
    docksInstance = createExportingDocks(fishCount=capacity + 40)
    docksInstance.userInterface.showOptions = MagicMock(return_value="1")

    # call
    docksInstance.exportFish()

    # check
    assert docksInstance.player.fishCount == 40
    assert "40 fish are still in the hold" in docksInstance.currentPrompt.text


def test_exportFish_reports_a_single_fish_left_in_the_hold():
    # prepare - one fish more than a Trawler can carry in one run
    capacity = business.tierInfo(2)["exportCapacity"]
    docksInstance = createExportingDocks(fishCount=capacity + 1)
    docksInstance.userInterface.showOptions = MagicMock(return_value="1")

    # call
    docksInstance.exportFish()

    # check
    assert docksInstance.player.fishCount == 1
    assert "1 fish is still in the hold." in docksInstance.currentPrompt.text


def test_exportFish_back_ships_nothing():
    # prepare - "Back" is the entry after the reachable markets
    docksInstance = createExportingDocks()
    backIndex = str(len(export.availableMarkets(docksInstance.player)) + 1)
    docksInstance.userInterface.showOptions = MagicMock(return_value=backIndex)
    startingDay = docksInstance.timeService.day

    # call
    docksInstance.exportFish()

    # check - no fish sold, no day lost
    assert docksInstance.player.fishCount == 100
    assert docksInstance.timeService.day == startingDay
    assert docksInstance.currentPrompt.text == "What would you like to do?"


def test_exportFish_stays_open_when_the_freight_is_unaffordable():
    # prepare - choose the pricier market with no money, then back out
    docksInstance = createExportingDocks(money=0)
    backIndex = str(len(export.availableMarkets(docksInstance.player)) + 1)
    docksInstance.userInterface.showOptions = MagicMock(side_effect=["2", backIndex])
    startingDay = docksInstance.timeService.day

    # call
    docksInstance.exportFish()

    # check - the player is told what went wrong and gets another choice
    assert docksInstance.player.fishCount == 100
    assert docksInstance.timeService.day == startingDay
    assert docksInstance.userInterface.showOptions.call_count == 2


def test_exportRefusal_explains_unaffordable_freight():
    # prepare
    docksInstance = createExportingDocks(money=5)
    market = export.EXPORT_MARKETS[1]

    # call
    docksInstance._runExport(market)

    # check - names the cost, the shortfall, and a way out
    text = docksInstance.currentPrompt.text
    assert market["name"] in text
    assert "$%d" % market["shippingCost"] in text
    assert "$5.00" in text
    assert "shop" in text


def test_exportRefusal_explains_an_empty_hold():
    # prepare
    docksInstance = createExportingDocks(fishCount=0)

    # call
    docksInstance._runExport(export.EXPORT_MARKETS[0])

    # check
    assert "no fish to ship" in docksInstance.currentPrompt.text


def test_exportRefusal_explains_a_boat_that_is_too_small():
    # prepare - a Trawler aimed at the tier 3 market
    docksInstance = createExportingDocks(tier=2)
    farMarket = next(m for m in export.EXPORT_MARKETS if m["minBoatTier"] == 3)

    # call
    docksInstance._runExport(farMarket)

    # check - says which boat would be needed
    text = docksInstance.currentPrompt.text
    assert farMarket["name"] in text
    assert business.tierInfo(farMarket["minBoatTier"])["name"] in text


def test_exportRefusal_explains_a_boat_that_is_too_damaged():
    # prepare - a Fishing Fleet laid up with damage, aimed at the far market
    docksInstance = createExportingDocks(tier=3)
    docksInstance.player.boats[0]["damage"] = 92
    farMarket = next(m for m in export.EXPORT_MARKETS if m["minBoatTier"] == 3)

    # call
    docksInstance._runExport(farMarket)

    # check - points at the repair, not at buying a boat she already is (#279)
    text = docksInstance.currentPrompt.text
    assert farMarket["name"] in text
    assert "too damaged to sail" in text
    assert "Manage Fleet" in text
    assert "You'd need" not in text
    assert docksInstance.player.fishCount == 100


def test_run_hides_export_when_the_only_crossing_boat_is_too_damaged():
    # prepare - the docks screen already calls her too damaged to sail
    docksInstance = createExportingDocks(tier=2)
    docksInstance.player.boats[0]["damage"] = 92
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Go Home")
    )

    # call
    docksInstance.run()

    # check - so she isn't offered for a crossing either (#279)
    options = docksInstance.userInterface.showOptions.call_args[0][1]
    assert "Export Fish to Other Villages" not in options


def test_exportStatus_names_the_sound_boat_rather_than_a_damaged_bigger_one():
    # prepare - a wrecked Fishing Fleet and a sound Trawler
    docksInstance = createExportingDocks(tier=2)
    docksInstance.player.boats[0]["name"] = "Gull"
    fleet = boats.addBoat(docksInstance.player, 3, name="Leviathan")
    fleet["damage"] = 92

    # call
    status = docksInstance._exportStatus()

    # check
    capacity = business.tierInfo(2)["exportCapacity"]
    assert "Gull can carry %d fish per run" % capacity in status
    assert "Leviathan" not in status


def test_exportStatus_describes_the_load():
    # prepare - more fish than the hold takes
    capacity = business.tierInfo(2)["exportCapacity"]
    docksInstance = createExportingDocks(fishCount=capacity + 10)

    # call
    status = docksInstance._exportStatus()

    # check
    assert "can carry %d fish per run" % capacity in status
    assert "leaving 10 for the next run" in status


def test_exportStatus_when_the_hold_is_empty():
    # prepare
    docksInstance = createExportingDocks(fishCount=0)

    # call
    status = docksInstance._exportStatus()

    # check
    assert "hold is empty" in status


def test_marketOption_shows_a_loss_as_a_loss():
    # prepare - one cheap fish against the priciest freight
    docksInstance = createExportingDocks(tier=3, fishCount=0)
    docksInstance.player.addFish("Minnow", 1)
    farMarket = max(export.EXPORT_MARKETS, key=lambda m: m["shippingCost"])

    # call
    line = docksInstance._marketOption(
        farMarket, export.buildCargo(docksInstance.player)
    )

    # check - reads as a loss rather than a negative "clear" figure
    assert "loss on this load" in line
    assert "$-" not in line


def test_exportFish_reports_an_eviction_from_the_day_that_passed():
    # prepare - renting, but broke enough that the day's rent can't be paid
    docksInstance = createExportingDocks()
    docksInstance.player.homeTier = 1

    def evictOnNewDay():
        docksInstance.player.homeTier = 0
        return {"evicted": True, "report": ["The Marauder landed 9 fish."]}

    docksInstance.timeService.increaseDay = MagicMock(side_effect=evictOnNewDay)
    docksInstance.userInterface.showOptions = MagicMock(return_value="1")

    # call
    docksInstance.exportFish()

    # check - the trip report mentions what happened while the player was away:
    # both the eviction and the fleet's own takings for the day.
    assert housing.EVICTION_MESSAGE in docksInstance.currentPrompt.text
    assert "The Marauder landed 9 fish." in docksInstance.currentPrompt.text


def createSailingDocks(role=None, tier=3, crew=2, damage=0, money=5000):
    """Docks with a crewed boat the player could take the helm of."""
    import src.business.boats as _boats

    docksInstance = createDocks()
    docksInstance.player.money = money
    boat = boats.addBoat(
        docksInstance.player, tier, role or _boats.ROLE_PIRACY, "Marauder"
    )
    for villager in villagers.VILLAGERS[:crew]:
        boats.hireWorker(docksInstance.player, villager["name"])
    if damage:
        boats.damageBoat(boat, damage)
    return docksInstance, boat


def voyageChooser(*wanted, **kwargs):
    """Drive the voyage menus by label prefix. Same idea as fleetChooser.

    `then` says what to do once the named choices run out: "back" picks the
    last entry (Back on the setup menus) and "first" picks the first. The leg
    menus need "first", because their last entry is now "Break off and run for
    home" - falling through to it would abort every voyage on leg one."""
    remaining = list(wanted)
    then = kwargs.get("then", "back")

    def choose(descriptor, options, unavailableOptions=None):
        if remaining:
            prefix = remaining.pop(0)
            for index, option in enumerate(options, start=1):
                if option.startswith(prefix):
                    return str(index)
        return "1" if then == "first" else str(len(options))

    return choose


def test_run_take_the_helm_appears_only_with_a_boat_that_can_sail():
    # prepare - a boat with nobody aboard can't be taken out
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 2, boats.ROLE_PIRACY)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Go Home")
    )
    docksInstance.run()

    # check
    assert (
        "Take the Helm" not in docksInstance.userInterface.showOptions.call_args[0][1]
    )

    # prepare - crew her
    boats.hireWorker(docksInstance.player, "Marta Kell")
    docksInstance.run()

    # check
    assert "Take the Helm" in docksInstance.userInterface.showOptions.call_args[0][1]


def test_run_take_the_helm_action():
    # prepare - find the entry by label, since crew/export entries also appear
    docksInstance, _ = createSailingDocks()
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Take the Helm")
    )
    docksInstance.takeTheHelm = MagicMock()

    # call
    result = docksInstance.run()

    # check
    docksInstance.takeTheHelm.assert_called_once()
    assert result == LocationType.DOCKS


def test_readyToSail_excludes_wrecks_crewless_boats_and_boats_already_out():
    # prepare - one of each problem, plus one that's fine
    docksInstance, ready = createSailingDocks()
    crewless = boats.addBoat(docksInstance.player, 2, boats.ROLE_HAULING, "Empty")
    wrecked = boats.addBoat(docksInstance.player, 2, boats.ROLE_HAULING, "Leaky Sue")
    away = boats.addBoat(docksInstance.player, 2, boats.ROLE_HAULING, "Gone")
    boats.hireWorker(docksInstance.player, "Piety Shaw")
    boats.hireWorker(docksInstance.player, "Nell Tarrow")
    boats.unassignCrew(docksInstance.player, ready["id"], "Piety Shaw")
    boats.assignCrew(docksInstance.player, wrecked["id"], "Piety Shaw")
    boats.unassignCrew(docksInstance.player, ready["id"], "Nell Tarrow")
    boats.assignCrew(docksInstance.player, away["id"], "Nell Tarrow")
    boats.damageBoat(wrecked, boats.UNSEAWORTHY_DAMAGE)
    away["atSea"] = True

    # call
    sailable = docksInstance.readyToSail()

    # check
    assert ready in sailable
    for boat in (crewless, wrecked, away):
        assert boat not in sailable
        assert docksInstance._cannotSailReason(boat)


def test_takeTheHelm_back_sails_nobody():
    # prepare
    docksInstance, boat = createSailingDocks()
    docksInstance.userInterface.showOptions = MagicMock(side_effect=voyageChooser())
    startingDay = docksInstance.timeService.day

    # call
    docksInstance.takeTheHelm()

    # check
    assert boats.isAtSea(boat) is False
    assert docksInstance.timeService.day == startingDay


def test_takeTheHelm_says_why_the_other_boats_are_staying_in():
    # prepare - a crewed boat that can sail, and one with nobody aboard
    docksInstance, _ = createSailingDocks()
    boats.addBoat(docksInstance.player, 2, boats.ROLE_HAULING, "Empty")
    docksInstance.userInterface.showOptions = MagicMock(side_effect=voyageChooser())

    # call
    docksInstance.takeTheHelm()

    # check - the idle boat is listed with its reason, and isn't an option
    descriptor, options = docksInstance.userInterface.showOptions.call_args[0]
    assert "Staying in: Empty has no crew aboard." in descriptor
    assert not any(option.startswith("Empty") for option in options)


def test_voyageStatus_shows_fish_in_the_hold_only_once_there_are_some():
    # prepare
    docksInstance, boat = createSailingDocks()
    voyage = adventures.startVoyage(boat, adventures.VOYAGE_PLANS[0], 10)
    voyage["money"] = 40

    # call / check - money alone while the hold has no fish
    assert docksInstance._voyageStatus(voyage).endswith("Hold $40")

    # prepare
    voyage["fish"] = 12

    # call / check
    assert docksInstance._voyageStatus(voyage).endswith("Hold $40 + 12 fish")


def test_a_voyage_sails_every_leg_costs_days_and_comes_home():
    # prepare - the shortest plan, full stores. Both dice are pinned: randint
    # to 0 so nothing damages the hull, and random high so the starvation roll
    # never lands - events that eat stores can otherwise empty a full load and
    # starve a small crew to nothing on the last leg, which founders her (see
    # the foundering test below).
    docksInstance, boat = createSailingDocks()
    plan = adventures.VOYAGE_PLANS[0]
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=voyageChooser(
            "Marauder", "A short run", "Full stores", then="first"
        )
    )
    docksInstance.userInterface.showDialogue = MagicMock()
    startingDay = docksInstance.timeService.day

    # call
    with patch("src.business.adventures.random.randint", return_value=0):
        with patch("src.business.adventures.random.random", return_value=0.99):
            docksInstance.takeTheHelm()

    # check - a day per leg, and she's back in the fleet
    assert docksInstance.timeService.day == startingDay + plan["legs"]
    assert boats.isAtSea(boat) is False
    assert docksInstance.stats.totalVoyagesCaptained == 1
    assert docksInstance.stats.totalVoyagesFoundered == 0
    # every leg showed its outcome, plus the homecoming
    assert docksInstance.userInterface.showDialogue.call_count == plan["legs"] + 1


def test_a_voyage_that_founders_ends_early():
    # prepare - a boat one knock from the bottom, and every event doing real
    # damage
    docksInstance, boat = createSailingDocks(damage=boats.MAX_DAMAGE - 5)
    boat["damage"] = boats.MAX_DAMAGE - 5  # damaged but still just seaworthy
    boats.repairBoat(docksInstance.player, boat["id"])
    boats.damageBoat(boat, boats.UNSEAWORTHY_DAMAGE - 1)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=voyageChooser(
            "Marauder", "The far water", "Full stores", then="first"
        )
    )
    docksInstance.userInterface.showDialogue = MagicMock()
    startingDay = docksInstance.timeService.day

    # call - every leg presents the leak, whose first choice always damages,
    # and every damage roll is at its worst. rollEvent draws from the role's
    # pool with random.choice, which the two random patches below never
    # covered: a run that drew driftwood, calm water or good grounds every
    # leg took no damage and never foundered, and the test failed about one
    # run in forty (#200).
    #
    # The roll is pinned on the module docks actually calls into. pytest.ini
    # puts both `.` and `src` on the path, so `from business import
    # adventures` (docks) and `from src.business import adventures` (this
    # file) load two separate module objects - a patch on the `src.`-prefixed
    # one never reaches docks, and the flake survived #201 that way. The
    # random patches are unaffected because `random` is one shared module
    # whichever way adventures was imported.
    sailedAdventures = docks.adventures
    leak = next(event for event in sailedAdventures.EVENTS if event["id"] == "leak")
    with patch.object(sailedAdventures, "rollEvent", return_value=leak):
        with patch("src.business.adventures.random.randint", return_value=99):
            with patch("src.business.adventures.random.random", return_value=0.0):
                docksInstance.takeTheHelm()

    # check - she came home early with nothing, but she came home. With 51%
    # of hull and a 99-point leak she goes down on the first leg, exactly.
    assert docksInstance.timeService.day == startingDay + 1
    assert docksInstance.stats.totalVoyagesFoundered == 1
    assert boat in docksInstance.player.boats
    assert boats.isAtSea(boat) is False
    assert boat["damage"] > boats.UNSEAWORTHY_DAMAGE


def test_a_voyage_pays_out_what_it_brought_home():
    # prepare - both dice pinned so the voyage runs its full length; the
    # payout is then the legs' own earnings
    docksInstance, boat = createSailingDocks(role=boats.ROLE_PIRACY)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=voyageChooser(
            "Marauder", "A short run", "Full stores", then="first"
        )
    )
    docksInstance.userInterface.showDialogue = MagicMock()

    # call
    with patch("src.business.adventures.random.randint", return_value=0):
        with patch("src.business.adventures.random.random", return_value=0.99):
            docksInstance.takeTheHelm()

    # check
    assert docksInstance.stats.totalMoneyFromVoyages > 0
    assert docksInstance.stats.totalVoyagesCaptained == 1


def test_provisioning_is_refused_when_the_stores_cannot_be_paid_for():
    # prepare - no money for even half rations
    docksInstance, boat = createSailingDocks(money=1)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=voyageChooser("Marauder", "A short run", "Full stores")
    )

    # call
    docksInstance.takeTheHelm()

    # check - she never left, and the message says what it would cost
    assert boats.isAtSea(boat) is False
    assert "stores" in docksInstance.currentPrompt.text
    assert "$1.00" in docksInstance.currentPrompt.text


def test_voyageReport_reads_as_a_homecoming():
    # prepare
    docksInstance, _ = createSailingDocks()

    # call
    report = docksInstance._voyageReport(
        {
            "boat": "Marauder",
            "foundered": False,
            "legsSailed": 7,
            "legs": 7,
            "money": 2600,
            "fish": 40,
            "crewLost": [],
            "hullDamage": 26,
        }
    )

    # check
    assert "Marauder comes home" in report
    assert "$2600" in report
    assert "40 fish" in report
    assert "all hands accounted for" in report


def test_voyageReport_reads_as_a_disaster_when_she_founders():
    # prepare
    docksInstance, _ = createSailingDocks()

    # call
    report = docksInstance._voyageReport(
        {
            "boat": "Marauder",
            "foundered": True,
            "legsSailed": 3,
            "legs": 11,
            "money": 0,
            "fish": 0,
            "crewLost": ["Owen Brackish"],
            "hullDamage": 92,
        }
    )

    # check - the cargo is gone, the crew member is named, the boat is still hers
    assert "hull gives" in report
    assert "lost overboard" in report
    assert "Owen Brackish did not come back" in report
    assert "3 days out of 11." in report


def test_a_voyage_that_loses_its_whole_crew_is_not_blamed_on_the_hull():
    # prepare - the real settle-up feeding the real report, with a sound hull
    # and nobody left aboard (#276)
    docksInstance, boat = createSailingDocks()
    voyage = adventures.startVoyage(boat, adventures.VOYAGE_PLANS[0], 0)
    while adventures.crewAboard(voyage):
        adventures.loseCrew(voyage)
    adventures.advanceLeg(voyage)

    # call
    summary = adventures.finishVoyage(docksInstance.player, voyage)
    report = docksInstance._voyageReport(summary)

    # check - the crew is the cause, and the repair bill has one on screen
    assert "The last of the crew is gone, 1 day out of 4." in report
    assert "beating on the rocks" in report
    assert "hull gives" not in report
    assert "on the pumps" not in report
    assert "lost overboard" in report


def test_voyageReport_says_day_for_a_foundering_on_the_first_leg():
    # prepare - the hull went on leg one
    docksInstance, _ = createSailingDocks()

    # call
    report = docksInstance._voyageReport(
        {
            "boat": "Marauder",
            "foundered": True,
            "legsSailed": 1,
            "legs": 4,
            "money": 0,
            "fish": 0,
            "crewLost": [],
            "hullDamage": 92,
        }
    )

    # check
    assert "The hull gives at last, 1 day out of 4." in report


def test_voyageReport_names_an_unnamed_hand_who_did_not_come_back():
    # prepare - a legacy crew, one of whom was lost at sea (#277)
    docksInstance, _ = createSailingDocks()

    # call
    report = docksInstance._voyageReport(
        {
            "boat": "Mule",
            "foundered": False,
            "legsSailed": 4,
            "legs": 4,
            "money": 300,
            "fish": 0,
            "crewLost": [],
            "handsLost": 1,
            "hullDamage": 0,
        }
    )

    # check - one short is not all hands accounted for
    assert "1 unnamed hand did not come back" in report
    assert "all hands accounted for" not in report


def test_voyageReport_reads_back_named_and_unnamed_losses_together():
    # prepare
    docksInstance, _ = createSailingDocks()

    # call
    report = docksInstance._voyageReport(
        {
            "boat": "Mule",
            "foundered": False,
            "legsSailed": 4,
            "legs": 4,
            "money": 300,
            "fish": 0,
            "crewLost": ["Owen Brackish"],
            "handsLost": 2,
            "hullDamage": 0,
        }
    )

    # check
    assert "Owen Brackish and 2 unnamed hands did not come back" in report


def test_a_voyage_that_loses_an_unnamed_hand_reports_it_on_the_way_home():
    # prepare - the real settle-up feeding the real report
    docksInstance, _ = createSailingDocks()
    player = docksInstance.player
    boat = boats.addBoat(player, 2, boats.ROLE_HAULING, "Mule")
    player.workers += 2
    boat["hands"] = 2
    voyage = adventures.startVoyage(boat, adventures.VOYAGE_PLANS[0], 20)
    adventures.loseCrew(voyage)
    voyage["status"] = "home"

    # call
    summary = adventures.finishVoyage(player, voyage, docksInstance.stats)
    report = docksInstance._voyageReport(summary)

    # check
    assert "1 unnamed hand did not come back" in report
    assert "all hands accounted for" not in report


def test_exportCapacity_prefers_a_hauling_boat():
    # prepare - the same hull, fishing then hauling
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 2, boats.ROLE_FISHING)
    asFishing = export.exportCapacity(docksInstance.player)

    # call
    boats.setRole(docksInstance.player, boat["id"], boats.ROLE_HAULING)

    # check - the cargo fit-out is the passive half of dedicating her to hauling
    assert export.exportCapacity(docksInstance.player) > asFishing


def test_fleetStatus_leads_with_income_against_payroll():
    # prepare - a fleet that earns and a crew that costs
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 2, boats.ROLE_HAULING, "Mule")
    boats.hireWorker(docksInstance.player, "Marta Kell")

    # call
    status = docksInstance._fleetStatus()

    # check - the player can see whether the fleet pays for itself without
    # doing the arithmetic themselves
    income = boats.fleetDailyIncome(docksInstance.player)
    payroll = boats.dailyPayroll(docksInstance.player)
    assert "Earning $%d" % income in status
    assert "Payroll $%d a day" % payroll in status
    assert "Net $%d" % (income - payroll) in status


def test_fleetStatus_names_the_crew_who_are_costing_without_earning():
    # prepare - a hand hired and then taken off the boat
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 2, boats.ROLE_HAULING)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    boats.unassignCrew(docksInstance.player, boat["id"], "Marta Kell")

    # call
    status = docksInstance._fleetStatus()

    # check
    assert "Ashore on full wages, earning nothing: Marta Kell" in status


def test_takeTheHelm_shows_what_each_boat_gives_up():
    # prepare - a crewed earner
    docksInstance, boat = createSailingDocks(role=boats.ROLE_HAULING)
    docksInstance.userInterface.showOptions = MagicMock(side_effect=voyageChooser())

    # call
    docksInstance.takeTheHelm()

    # check - the opportunity cost of taking her out is on the line the player
    # is choosing from, not left for them to work out
    options = docksInstance.userInterface.showOptions.call_args[0][1]
    assert "gives up $%d/day" % boats.dailyIncome(boat) in options[0]


def test_plan_menu_shows_money_not_a_multiplier():
    # prepare
    docksInstance, boat = createSailingDocks(role=boats.ROLE_PIRACY)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=voyageChooser("Marauder")
    )

    # call
    docksInstance.takeTheHelm()

    # check - each plan quotes what it's worth, so the player can weigh it
    # against what they're giving up without doing the arithmetic
    options = docksInstance.userInterface.showOptions.call_args[0][1]
    for plan, option in zip(adventures.VOYAGE_PLANS, options):
        money, _ = adventures.estimateVoyage(boat, plan)
        assert "about $%d if it goes well" % money in option
        assert "x%.1f" % plan["rewardMultiplier"] not in option


def test_the_prompt_speaks_to_the_captain_while_at_sea():
    # prepare
    docksInstance, boat = createSailingDocks()
    prompts = []

    def capture(descriptor, options):
        prompts.append(docksInstance.currentPrompt.text)
        return "1"

    docksInstance.userInterface.showOptions = MagicMock(side_effect=capture)
    docksInstance.userInterface.showDialogue = MagicMock()

    # call
    with patch("src.business.adventures.random.randint", return_value=0):
        with patch("src.business.adventures.random.random", return_value=0.99):
            docksInstance.takeTheHelm()

    # check - the village's standing prompt doesn't follow you out to sea
    assert "Your call, captain." in prompts


def test_provisioning_says_when_each_option_runs_out():
    # prepare - the longest voyage, where short rations are certain starvation
    docksInstance, boat = createSailingDocks(crew=3)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=voyageChooser("Marauder", "The far water")
    )

    # call
    docksInstance.takeTheHelm()

    # check - an option that starves the crew says so, instead of sitting
    # neutrally next to the ones that don't
    options = docksInstance.userInterface.showOptions.call_args[0][1]
    assert any("lasts the voyage" in option for option in options)
    assert any("runs out on day" in option for option in options)
    descriptor = docksInstance.userInterface.showOptions.call_args[0][0]
    assert descriptor.startswith("3 hands aboard for 11 days.")


def test_provisioning_says_hand_for_a_crew_of_one():
    # prepare - a boat with a single hand aboard
    docksInstance, boat = createSailingDocks(crew=1)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=voyageChooser("Marauder", "A short run")
    )

    # call
    docksInstance.takeTheHelm()

    # check
    descriptor = docksInstance.userInterface.showOptions.call_args[0][0]
    assert descriptor.startswith("1 hand aboard for 4 days.")


def test_provisioning_warns_before_sailing_a_damaged_hull():
    # prepare - a boat that can legally sail but shouldn't go far
    docksInstance, boat = createSailingDocks(damage=boats.UNSEAWORTHY_DAMAGE - 1)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=voyageChooser("Marauder", "The far water")
    )

    # call
    docksInstance.takeTheHelm()

    # check - the risk is flagged before departure, with the cost of avoiding it
    descriptor = docksInstance.userInterface.showOptions.call_args[0][0]
    assert "already %d%% damaged" % boat["damage"] in descriptor
    assert "$%d would put her right" % boats.repairCost(boat) in descriptor


def test_a_sound_hull_gets_no_scare_message():
    # prepare
    docksInstance, boat = createSailingDocks()
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=voyageChooser("Marauder", "A short run")
    )

    # call
    docksInstance.takeTheHelm()

    # check - warnings that fire when nothing is wrong stop being read
    assert "damaged" not in docksInstance.userInterface.showOptions.call_args[0][0]


def test_repair_refusal_points_at_a_way_out():
    # prepare
    docksInstance, boat = createSailingDocks(money=1)
    boats.damageBoat(boat, 40)
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=voyageChooser("Marauder")
    )

    # call
    docksInstance._repairBoat()

    # check - says what it costs, what they have, and how to close the gap
    text = docksInstance.currentPrompt.text
    assert "$%d" % boats.repairCost(boat) in text
    assert "shop" in text


def test_the_hold_is_on_screen_during_the_voyage():
    # prepare
    docksInstance, boat = createSailingDocks()
    _, _, voyage = None, None, None
    descriptors = []

    def capture(descriptor, options):
        descriptors.append(descriptor)
        return "1"

    docksInstance.userInterface.showOptions = MagicMock(side_effect=capture)
    docksInstance.userInterface.showDialogue = MagicMock()

    # call
    with patch("src.business.adventures.random.randint", return_value=0):
        with patch("src.business.adventures.random.random", return_value=0.99):
            docksInstance.takeTheHelm()

    # check - what the voyage has earned is visible, not just what's left of it
    legScreens = [d for d in descriptors if d.startswith("LEG ")]
    assert legScreens
    assert all("Hold $" in screen for screen in legScreens)
    # and it climbs as the legs are sailed
    assert legScreens[0] != legScreens[-1]


def test_breaking_off_ends_the_voyage_early_and_keeps_what_was_taken():
    # prepare - sail one leg, then break off (always the last option)
    docksInstance, boat = createSailingDocks()
    startingDay = docksInstance.timeService.day
    calls = {"n": 0}

    def choose(descriptor, options):
        calls["n"] += 1
        if calls["n"] <= 3:  # boat, plan, stores
            return "1"
        return str(len(options))  # break off

    docksInstance.userInterface.showOptions = MagicMock(side_effect=choose)
    docksInstance.userInterface.showDialogue = MagicMock()

    # call
    docksInstance.takeTheHelm()

    # check - home early, boat intact, and not counted as a founder
    assert boats.isAtSea(boat) is False
    assert (
        docksInstance.timeService.day < startingDay + adventures.VOYAGE_PLANS[0]["legs"]
    )
    assert docksInstance.stats.totalVoyagesFoundered == 0
    assert docksInstance.stats.totalVoyagesCaptained == 1


def test_the_docks_screen_flags_a_fleet_that_needs_attention():
    # prepare - an idle boat and a hand ashore
    docksInstance = createDocks()
    crewed = boats.addBoat(docksInstance.player, 2, boats.ROLE_HAULING, "Mule")
    boats.addBoat(docksInstance.player, 2, boats.ROLE_HAULING, "Spare")
    boats.hireWorker(docksInstance.player, "Marta Kell")
    boats.hireWorker(docksInstance.player, "Owen Brackish")
    boats.unassignCrew(docksInstance.player, crewed["id"], "Owen Brackish")
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Go Home")
    )

    # call
    docksInstance.run()

    # check - the player finds out here, rather than only by opening the fleet
    # screen and reading every line
    descriptor = docksInstance.userInterface.showOptions.call_args[0][0]
    assert "Needs attention:" in descriptor
    assert "Spare sitting idle" in descriptor


def test_the_docks_screen_stays_quiet_when_nothing_is_wrong():
    # prepare
    docksInstance = createDocks()
    boats.addBoat(docksInstance.player, 2, boats.ROLE_HAULING)
    boats.hireWorker(docksInstance.player, "Marta Kell")
    docksInstance.userInterface.showOptions = MagicMock(return_value="3")

    # call
    docksInstance.run()

    # check
    assert (
        "Needs attention" not in docksInstance.userInterface.showOptions.call_args[0][0]
    )


def test_run_shows_only_fishing_to_a_brand_new_player():
    # prepare - nothing unlocked yet (see src/progression)
    docksInstance = createDocks(unlocked=False)
    docksInstance.userInterface.showOptions = MagicMock(side_effect=dockChooser("Fish"))
    docksInstance.fish = MagicMock()

    # call
    docksInstance.run()

    # check - one thing to do, plus a way out of the game
    options = docksInstance.userInterface.showOptions.call_args[0][1]
    assert options == ["Fish", "Quit"]


def test_run_reveals_each_docks_entry_as_it_is_unlocked():
    # prepare
    docksInstance = createDocks(unlocked=False)
    docksInstance.userInterface.showOptions = MagicMock(side_effect=dockChooser("Fish"))
    docksInstance.fish = MagicMock()

    for feature, label in (
        (progression.SHOP, "Go to Shop"),
        (progression.HOME, "Go Home"),
        (progression.TALK, "Talk to Sam the Dock Worker"),
        (progression.BANK, "Go to Bank"),
        (progression.FLEET, "Manage Fleet"),
        (progression.TAVERN, "Go to Tavern"),
    ):
        # call - before the unlock
        docksInstance.run()

        # check
        assert label not in docksInstance.userInterface.showOptions.call_args[0][1]

        # prepare/call - and after it
        docksInstance.stats.unlockedFeatures.append(feature)
        docksInstance.run()

        # check
        assert label in docksInstance.userInterface.showOptions.call_args[0][1]


def test_run_new_entries_are_appended_below_the_familiar_ones():
    # prepare - the menu grows downward, so an option the player already knows
    # keeps its number when a new one shows up
    docksInstance = createDocks(unlocked=False)
    docksInstance.userInterface.showOptions = MagicMock(side_effect=dockChooser("Fish"))
    docksInstance.fish = MagicMock()
    docksInstance.stats.unlockedFeatures.append(progression.SHOP)
    docksInstance.run()
    before = docksInstance.userInterface.showOptions.call_args[0][1]

    # call
    docksInstance.stats.unlockedFeatures.append(progression.HOME)
    docksInstance.run()

    # check
    after = docksInstance.userInterface.showOptions.call_args[0][1]
    assert after[: len(before) - 1] == before[:-1]  # everything above Quit holds
    assert after.index("Go Home") == len(before) - 1


def test_run_quit_action_ends_the_run():
    # prepare - the docks are where a new player starts, so quitting has to be
    # possible before the home menu has been unlocked
    docksInstance = createDocks(unlocked=False)
    docksInstance.userInterface.showOptions = MagicMock(side_effect=dockChooser("Quit"))

    # call
    nextLocation = docksInstance.run()

    # check
    assert nextLocation == LocationType.NONE


def test_locations_dialogue_only_describes_places_the_player_has_found():
    # prepare
    docksInstance = createDocks(unlocked=False)

    # check - Sam has nothing to point at before the player has done anything
    text = docksInstance._locationsDialogue()
    assert "bank" not in text
    assert "Wet your line" in text

    # prepare - the shop opens up
    docksInstance.stats.unlockedFeatures.append(progression.SHOP)

    # check
    text = docksInstance._locationsDialogue()
    assert "Gilbert's shop" in text
    assert "Old Tom" not in text
    assert "in your own time" in text


def test_locations_dialogue_covers_the_whole_village_once_it_is_open():
    # prepare
    docksInstance = createDocks()

    # call
    text = docksInstance._locationsDialogue()

    # check
    assert "your home" in text
    assert "Gilbert's shop" in text
    assert "Old Tom" in text
    assert "the bank" in text
    assert "in your own time" not in text


def test_sam_fishing_explanation_quotes_the_base_reaction_window():
    # prepare - rod level 1 is the base window
    docksInstance = createDocks()
    assert docksInstance.player.rodLevel == 1

    # call
    response = docksInstance._howToFishDialogue()

    # check
    assert "within 2 seconds" not in response
    assert "%.1f seconds" % docks.REACTION_BASE_WINDOW in response


def test_sam_fishing_explanation_widens_with_rod_level():
    # prepare - a maxed-out rod widens the window well past the base 2.0s
    docksInstance = createDocks()
    docksInstance.player.rodLevel = 10
    expectedWindow = docks.REACTION_BASE_WINDOW + 9 * docks.ROD_WINDOW_STEP

    # call
    response = docksInstance._howToFishDialogue()

    # check
    assert "%.1f seconds" % expectedWindow in response
    assert "%.1f seconds" % docks.REACTION_BASE_WINDOW not in response


def unavailableLabels(showOptionsMock):
    """{option label: reason} from the last showOptions call, so a test can say
    which entry was greyed out without depending on its position."""
    call = showOptionsMock.call_args
    options = call[0][1]
    reasons = call[0][2] if len(call[0]) > 2 else {}
    return {options[number - 1]: reason for number, reason in (reasons or {}).items()}


def test_run_greys_out_fishing_when_the_player_is_out_of_energy():
    # prepare - below the cost of a single hour, fishing is refused, so the
    # option says so instead of the player finding out by picking it
    docksInstance = createDocks()
    docksInstance.player.energy = docks.FISHING_ENERGY_COST - 1
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Go Home")
    )

    # call
    docksInstance.run()

    # check
    marked = unavailableLabels(docksInstance.userInterface.showOptions)
    assert marked == {"Fish": "needs 10 energy - sleep at home"}


def test_run_leaves_fishing_available_with_energy_to_spare():
    # prepare
    docksInstance = createDocks()
    docksInstance.player.energy = docks.FISHING_ENERGY_COST
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Go Home")
    )

    # call
    docksInstance.run()

    # check - nothing on the docks menu is greyed out
    assert unavailableLabels(docksInstance.userInterface.showOptions) == {}


def test_run_leaves_fishing_available_in_operator_mode():
    # prepare - operator mode ignores energy (Player.hasEnergy), so the option
    # must not be greyed out for an operator with an empty bar
    docksInstance = createDocks()
    docksInstance.player.energy = 0
    docksInstance.player.operatorMode = True
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=dockChooser("Go Home")
    )

    # call
    docksInstance.run()

    # check
    assert unavailableLabels(docksInstance.userInterface.showOptions) == {}


def test_manageFleet_greys_out_a_boat_the_player_cannot_afford():
    # prepare - the only fleet entry with no boats yet is buying one
    docksInstance = createDocks()
    docksInstance.player.money = business.tierInfo(1)["cost"] - 1
    docksInstance.userInterface.showOptions = MagicMock(side_effect=fleetChooser())

    # call
    docksInstance.manageFleet()

    # check
    marked = unavailableLabels(docksInstance.userInterface.showOptions)
    assert list(marked.values()) == ["not enough money"]
    assert list(marked)[0].startswith("Buy a")


def test_repair_menu_greys_out_a_hull_the_player_cannot_pay_for():
    # prepare - a damaged boat and not enough money for her bill; the greying
    # happens on the boat chooser, where the per-hull cost differs
    docksInstance = createDocks()
    boat = boats.addBoat(docksInstance.player, 1)
    boat["damage"] = 3
    cost = boats.repairCost(boat)
    docksInstance.player.money = cost - 1
    docksInstance.userInterface.showOptions = MagicMock(side_effect=fleetChooser())

    # call
    docksInstance._repairBoat()

    # check - the boat's own row carries the bill she can't cover; Back is not
    # marked, so the player can always leave
    call = docksInstance.userInterface.showOptions.call_args
    assert call[0][2] == {1: "repair costs $%d" % cost}
    assert call[0][1][-1] == "Back"


def test_fish_reports_what_the_fleet_did_while_the_player_was_on_the_water():
    # A trip long enough to cross 8am used to read only the "evicted" flag and
    # drop the fleet's overnight report, so a crew member who didn't come back
    # went unmentioned until the player happened to open Manage Fleet.
    docksInstance = createDocks()
    docksInstance.userInterface.lotsOfSpace = MagicMock()
    docksInstance.userInterface.divider = MagicMock()
    docksInstance.userInterface.timedKeyPress = MagicMock(return_value=0.5)

    with patch("src.location.docks.random.randint", side_effect=[3, 6]):
        # the day rolls over partway through the trip, with news
        docksInstance.timeService.increaseTime = MagicMock(
            side_effect=[
                {"evicted": False, "report": []},
                {"evicted": False, "report": ["The Marauder came home a man short."]},
                {"evicted": False, "report": []},
            ]
        )

        # call
        docksInstance.fish()

    # check - the trip's own message still leads, with the day's news after it
    assert "You caught" in docksInstance.currentPrompt.text
    assert "The Marauder came home a man short." in docksInstance.currentPrompt.text


def test_a_voyage_leg_reports_what_happened_back_home():
    # Each leg rolls a day, which runs wages, rent and eviction at home. The
    # leg used to bind nothing from increaseDay(), so a player could sail a
    # multi-day voyage and come home evicted with nothing having said so.
    docksInstance, boat = createSailingDocks()
    docksInstance.userInterface.showOptions = MagicMock(
        side_effect=voyageChooser(
            "Marauder", "A short run", "Full stores", then="first"
        )
    )
    docksInstance.userInterface.showDialogue = MagicMock()
    docksInstance.timeService.increaseDay = MagicMock(
        return_value={"evicted": True, "report": ["The fleet landed 9 fish."]}
    )

    # call
    with patch("src.business.adventures.random.randint", return_value=0):
        with patch("src.business.adventures.random.random", return_value=0.99):
            docksInstance.takeTheHelm()

    # check - the news is on the same screen as the leg that caused it
    said = "\n".join(
        call[0][0] for call in docksInstance.userInterface.showDialogue.call_args_list
    )
    assert "The fleet landed 9 fish." in said
    assert housing.EVICTION_MESSAGE in said
