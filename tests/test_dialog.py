import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.brain import make_brain
from app.dialog import CallSession
from app.knowledge import KnowledgeBase

KB = KnowledgeBase.load()


def new_session():
    brain, llm = make_brain(KB)
    s = CallSession(KB, brain, llm)
    s.handle({"type": "setup", "from": "+15550001111"})
    return s


def say(session, text):
    replies = session.handle({"type": "prompt", "voicePrompt": text})
    assert replies and replies[0]["type"] in ("text", "end"), replies
    return replies[0].get("token") or replies[0].get("finalText", "")


class DialogTests(unittest.TestCase):
    def test_greeting_on_setup(self):
        brain, _ = make_brain(KB)
        s = CallSession(KB, brain)
        out = s.handle({"type": "setup"})
        self.assertIn("Hobby Home Fun", out[0]["token"])

    def test_hours_question(self):
        self.assertIn("Saturday", say(new_session(), "What time do you close on Saturday?"))

    def test_product_question(self):
        self.assertIn("$14.99", say(new_session(), "How much is the harmonica?"))

    def test_order_two_turn_flow(self):
        s = new_session()
        first = say(s, "Where is my package?")
        self.assertIn("order number", first)
        second = say(s, "It's HHF-1002")
        self.assertIn("processing", second)

    def test_order_one_turn(self):
        self.assertIn("delivered", say(new_session(), "Track order HHF-1003"))

    def test_returns_policy(self):
        self.assertIn("30 days", say(new_session(), "What is your return policy?"))

    def test_shipping_policy(self):
        self.assertIn("$3.99", say(new_session(), "How much does shipping cost?"))

    def test_callback_flow_collects_name_and_number(self):
        s = new_session()
        say(s, "Can someone call me back?")
        say(s, "Ernestine Garton")
        done = say(s, "555 202 4567")
        self.assertIn("5552024567", done)
        self.assertEqual(s.callback["name"], "Ernestine Garton")

    def test_spelled_out_number(self):
        s = new_session()
        say(s, "Please call me back")
        say(s, "Sam Ortiz")
        done = say(s, "five five five, two zero two, four five six seven")
        self.assertIn("5552024567", done)

    def test_human_request_goes_to_callback(self):
        s = new_session()
        reply = say(s, "I want to talk to a real person")
        self.assertIn("call", reply.lower())
        self.assertEqual(s.pending, "callback_name")

    def test_goodbye_ends_call(self):
        s = new_session()
        out = s.handle({"type": "prompt", "voicePrompt": "That's all, bye"})
        self.assertEqual(out[0]["type"], "end")
        self.assertEqual(s.state, "ended")

    def test_unknown_streak_offers_callback(self):
        s = new_session()
        say(s, "Do you sell tractor insurance?")
        say(s, "What about moon rocks?")
        third = say(s, "Can you repair my truck?")
        self.assertEqual(s.pending, "callback_name")
        self.assertIn("call you back", third)

    def test_interrupt_stops_speaking(self):
        s = new_session()
        s.speaking = True
        out = s.handle({"type": "interrupt", "utteranceUntilInterrupt": "Thanks for call"})
        self.assertEqual(out, [])
        self.assertFalse(s.speaking)
        self.assertTrue(s.interrupted)

    def test_dtmf_zero_means_human(self):
        s = new_session()
        s.handle({"type": "dtmf", "digit": "0"})
        self.assertEqual(s.pending, "callback_name")

    def test_empty_prompt_reprompts(self):
        self.assertIn("didn't catch", say(new_session(), "   "))


if __name__ == "__main__":
    unittest.main()
