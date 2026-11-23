
import unittest

from app.models.pmc_opening_dialogues import (
    OPENING_DIALOGUE_QUEST_IDS,
    is_opening_trader_dialogue,
)


OPERATION_AQUARIUS = "59689fbd86f7740d137ebfc4"
THERAPIST = "54cb57776803fa99248b456e"


def sample_task(
    quest_id=OPERATION_AQUARIUS,
    requirement_type="dialogue",
    trader=THERAPIST,
):
    return {
        "id": quest_id,
        "trader": trader,
        "otherRequirements": [{
            "type": requirement_type,
            "traders": [THERAPIST],
        }],
    }


class OpeningDialogueTests(unittest.TestCase):

    def test_known_opening_dialogue(self):
        self.assertTrue(
            is_opening_trader_dialogue(sample_task())
        )

    def test_unknown_quest_is_not_approved(self):
        self.assertFalse(
            is_opening_trader_dialogue(
                sample_task(quest_id="unknown")
            )
        )

    def test_global_variable_is_not_approved(self):
        self.assertFalse(
            is_opening_trader_dialogue(
                sample_task(requirement_type="globalVariable")
            )
        )

    def test_different_trader_is_not_approved(self):
        self.assertFalse(
            is_opening_trader_dialogue(
                sample_task(trader="another-trader")
            )
        )

    def test_missing_requirements_are_not_approved(self):
        task = sample_task()
        task["otherRequirements"] = []

        self.assertFalse(
            is_opening_trader_dialogue(task)
        )

    def test_only_twelve_curated_ids(self):
        self.assertEqual(
            len(OPENING_DIALOGUE_QUEST_IDS), 12
        )


if __name__ == "__main__":
    unittest.main()
