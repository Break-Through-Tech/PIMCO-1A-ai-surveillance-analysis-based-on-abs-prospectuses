"""UI flow checks with a fake pipeline; no API calls or corpus changes."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def fake_answer(question, **filters):
    return {
        "answer": f"Test response to {question} [1]",
        "citation_validation": {"issues": []},
        "cited": [1],
        "passages": [{
            "section_title": "Test section",
            "text": "Test evidence, used only by the automated UI check.",
            "deals": [{"deal_name": "Test filing", "series": "",
                       "filing_date": "2026-01-01", "page": "12",
                       "doc_url": "https://www.sec.gov/"}],
        }],
    }


class CompletedJob:
    def __init__(self, question, **filters):
        from rag_pipeline import run_pipeline
        self.error = None
        try:
            self.value = run_pipeline(question, **filters)
        except Exception as error:
            self.error = error

    def done(self):
        return True

    def result(self):
        if self.error:
            raise self.error
        return self.value

    def close(self):
        pass


class WaitingJob:
    def __init__(self, *args, **kwargs):
        self.closed = False
        self.finished = False

    def done(self):
        return self.finished

    def result(self):
        return fake_answer("Late answer")

    def close(self):
        self.closed = True


class ChatFlowTests(unittest.TestCase):
    def setUp(self):
        worker_patch = patch("query_job.QueryJob", side_effect=CompletedJob)
        self.worker = worker_patch.start()
        self.addCleanup(worker_patch.stop)

    def check_render(self, app):
        self.assertFalse(app.exception, [e.message for e in app.exception])

    @patch("rag_pipeline.run_pipeline", side_effect=fake_answer)
    def test_conversation_and_scope(self, pipeline):
        app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
        self.check_render(app)
        self.assertEqual(app.title[0].value, "ABS Prospectus Assistant")
        self.assertTrue(any('<h2 class="welcome-headline"' in m.value for m in app.markdown))
        self.assertFalse(any(b.key and b.key.startswith("recent_") for b in app.button))
        self.assertFalse(any("Next question ·" in c.value or "Session only" in c.value for c in app.caption))
        self.assertFalse(any("Each question is answered independently" in c.value or "Select a suggestion" in c.value for c in app.caption))
        self.assertFalse(any(m.value == "**Your question**" for m in app.markdown))
        selected_question = app.button(key="example_0").label
        app.button(key="example_0").click().run()
        self.check_render(app)
        self.assertEqual(app.chat_input[0].value, selected_question)
        self.assertEqual(app.session_state["messages"], [])
        pipeline.assert_not_called()

        # Selecting alone must not hide suggestions; sending the selected text must.
        self.assertTrue(any(b.key == "example_1" for b in app.button))
        app.chat_input[0].set_value(selected_question).run()
        self.check_render(app)
        self.assertEqual(app.title[0].value, "ABS Prospectus Assistant")
        self.assertFalse(any(b.key == "example_0" for b in app.button))
        self.assertFalse(any('<h2 class="welcome-headline"' in m.value for m in app.markdown))
        self.assertFalse(any("Select a suggestion" in c.value for c in app.caption))
        self.assertFalse(any("Each question is answered independently" in c.value for c in app.caption))
        self.assertFalse(app.chat_input[0].disabled)
        self.assertEqual(len(app.chat_message), 2)
        original_scope = app.session_state["messages"][1]["scope"]

        app.selectbox[1].select("2025").run()
        self.check_render(app)
        self.assertEqual(len(app.session_state["messages"]), 2)
        self.assertEqual(app.session_state["messages"][1]["scope"], original_scope)
        self.assertEqual(pipeline.call_count, 1)
        app.chat_input[0].set_value("Second question").run()
        self.check_render(app)
        self.assertEqual(len(app.chat_message), 4)
        self.assertEqual(pipeline.call_count, 2)
        self.assertEqual(pipeline.call_args.args, ("Second question",))
        self.assertEqual(pipeline.call_args.kwargs["year"], "2025")
        self.assertNotIn("history", pipeline.call_args.kwargs)
        self.assertIn("Year: 2025", app.session_state["messages"][3]["scope"])
        self.assertEqual(len(app.dataframe), 2)  # one Relevant deals table per answer
        self.assertEqual(sum("Test section" in e.label for e in app.expander), 2)
        # A normal rerun preserves history and sources without calling the backend.
        app.run()
        self.assertEqual(pipeline.call_count, 2)
        self.assertEqual(len(app.chat_message), 4)
        self.assertFalse(any(m.value == "#### Answer" for m in app.markdown))
        self.assertTrue(any(c.value == "Filters applied: None" for c in app.caption))
        self.assertTrue(any(c.value == "Filters applied: Year: 2025" for c in app.caption))
        app.button(key="clear_conversation").click().run()
        self.check_render(app)
        self.assertEqual(app.session_state["messages"], [])
        self.assertEqual(len(app.title), 1)
        self.assertTrue(any('<h2 class="welcome-headline"' in m.value for m in app.markdown))
        self.assertTrue(any(b.key == "example_0" for b in app.button))
        self.assertFalse(any("Each question is answered independently" in c.value for c in app.caption))
        self.assertFalse(any(b.key and b.key.startswith("recent_") for b in app.button))

    @patch("rag_pipeline.run_pipeline", side_effect=RuntimeError("Test failure"))
    def test_error_survives_rerun(self, pipeline):
        app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
        app.chat_input[0].set_value("Failing question").run()
        self.check_render(app)
        self.assertEqual(len(app.error), 1)
        self.assertEqual(len(app.session_state["messages"]), 2)
        app.run()
        self.assertEqual(pipeline.call_count, 1)
        self.assertEqual(len(app.error), 1)

    @patch("rag_pipeline.run_pipeline", side_effect=fake_answer)
    def test_recent_chats_and_clear_isolation(self, pipeline):
        app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
        app.chat_input[0].set_value("First chat question").run()
        self.check_render(app)
        first_chat = app.session_state["active_chat"]
        first_messages = list(app.session_state["messages"])
        self.assertEqual(app.button(key=f"recent_{first_chat}").label, "First chat question")

        app.button(key="new_chat").click().run()
        second_chat = app.session_state["active_chat"]
        self.assertNotEqual(first_chat, second_chat)
        self.assertEqual(app.session_state["messages"], [])
        self.assertTrue(any(b.key == "example_0" for b in app.button))
        self.assertTrue(any('<h2 class="welcome-headline"' in m.value for m in app.markdown))
        self.assertEqual(sum(bool(b.key and b.key.startswith("recent_")) for b in app.button), 1)
        self.assertFalse(any(b.key == f"recent_{second_chat}" for b in app.button))
        app.selectbox[1].select("2025").run()
        app.chat_input[0].set_value("Second chat question").run()
        self.check_render(app)
        second_messages = list(app.session_state["messages"])
        self.assertIn("Year: 2025", second_messages[1]["scope"])

        app.button(key=f"recent_{first_chat}").click().run()
        self.check_render(app)
        self.assertEqual(app.selectbox(key="filter_year").value, "All")
        self.assertEqual(app.session_state["messages"], first_messages)
        self.assertEqual(len(app.dataframe), 1)
        self.assertEqual(pipeline.call_count, 2)
        app.button(key="clear_conversation").click().run()
        self.assertEqual(app.session_state["messages"], [])
        self.assertEqual(app.session_state["chats"][second_chat]["messages"], second_messages)
        self.assertFalse(any(b.key == f"recent_{first_chat}" for b in app.button))
        app.button(key=f"recent_{second_chat}").click().run()
        self.check_render(app)
        self.assertEqual(app.selectbox(key="filter_year").value, "2025")
        self.assertEqual(app.session_state["messages"], second_messages)
        self.assertEqual(pipeline.call_count, 2)
        self.assertFalse(any("Session only" in c.value for c in app.caption))

    @patch("rag_pipeline.run_pipeline", side_effect=fake_answer)
    def test_all_filter_settings_restore(self, pipeline):
        app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
        app.selectbox(key="filter_year").select("2024").run()
        issuer = app.selectbox(key="filter_issuer").options[1]
        asset = app.selectbox(key="filter_asset").options[1]
        app.selectbox(key="filter_issuer").select(issuer).run()
        app.selectbox(key="filter_asset").select(asset).run()
        app.selectbox(key="filter_retrieval").select("Keyword baseline").run()
        app.slider(key="filter_top_k").set_value(3).run()
        app.chat_input[0].set_value("First chat with filters").run()
        first_id = app.session_state["active_chat"]
        original_scope = app.session_state["messages"][1]["scope"]
        app.button(key="new_chat").click().run()
        self.assertEqual(app.selectbox(key="filter_year").value, "All")
        self.assertEqual(app.slider(key="filter_top_k").value, 8)
        app.chat_input[0].set_value("Default chat").run()
        app.button(key=f"recent_{first_id}").click().run()
        self.check_render(app)
        self.assertEqual(app.selectbox(key="filter_issuer").value, issuer)
        self.assertEqual(app.selectbox(key="filter_asset").value, asset)
        self.assertEqual(app.selectbox(key="filter_year").value, "2024")
        self.assertEqual(app.selectbox(key="filter_retrieval").value, "Keyword baseline")
        self.assertEqual(app.slider(key="filter_top_k").value, 3)
        app.chat_input[0].set_value("Another question in first chat").run()
        self.check_render(app)
        self.assertEqual(pipeline.call_args.kwargs, dict(issuer=issuer, year="2024", asset_class=asset, backend="tfidf", top_k=3))
        self.assertEqual(app.session_state["messages"][1]["scope"], original_scope)
        self.assertEqual(len(app.sidebar.selectbox), 4)
        panel = next(e for e in app.sidebar.expander if e.label == "Search filters")
        self.assertFalse(panel.proto.expanded)
        self.assertEqual(len(panel.selectbox), 4)
        self.assertEqual(len(panel.slider), 1)

    def test_long_answer_and_passage(self):
        result = fake_answer("Long question")
        result["answer"] = ("Long answer paragraph.\n\n" * 200) + "[1]"
        result["passages"][0]["text"] = "Supporting passage sentence. " * 500
        with patch("rag_pipeline.run_pipeline", return_value=result):
            app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
            app.chat_input[0].set_value("Long question").run()
            self.check_render(app)
            self.assertTrue(any(m.value == result["answer"] for m in app.markdown))
            self.assertEqual(app.text[0].value, result["passages"][0]["text"].strip())
            self.assertFalse(app.chat_input[0].disabled)

    def test_sources_deals_and_uncited_passages(self):
        def deal(name, series, accession):
            return {"deal_name": name, "series": series, "accession": accession,
                    "filing_date": "2025-05-01", "asset_class": "Credit card", "page": "7",
                    "doc_url": f"https://www.sec.gov/{accession}.htm"}
        trust_a = deal("Card_Master Trust", "Series 2025-1", "0001")
        trust_b = deal("Card_Master Trust", "Series 2025-2", "0002")
        result = {
            "answer": "Collections go to the collection account [1][2].",
            "citation_validation": {"issues": []}, "cited": [1, 2],
            "passages": [
                {"section_title": "Collections", "text": "Passage one.", "n_deals": 2,
                 "deals": [trust_a, trust_b]},
                {"section_title": "Accounts", "text": "Passage two.", "n_deals": 1,
                 "deals": [trust_a]},
                {"section_title": "Servicing", "text": "Passage three, not cited.", "n_deals": 1,
                 "deals": [trust_b]},
            ],
        }
        with patch("rag_pipeline.run_pipeline", return_value=result):
            app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
            app.chat_input[0].set_value("Where do collections go?").run()
        self.check_render(app)

        # Each deal appears once, carrying every citation it backs; series stay distinct.
        table = app.dataframe[0].value
        self.assertEqual(list(table["Deal"]), ["Card_Master Trust Series 2025-1",
                                               "Card_Master Trust Series 2025-2"])
        self.assertEqual(list(table["Cited in"]), ["[1] [2]", "[1]"])
        self.assertEqual(list(table["Prospectus"]), [trust_a["doc_url"], trust_b["doc_url"]])

        labels = [e.label for e in app.expander]
        self.assertIn("[1] Collections · Card_Master Trust Series 2025-1 +1 more", labels)
        self.assertIn("1 other retrieved passage, not cited", labels)
        self.assertIn("Passage three, not cited.", [t.value for t in app.text])
        # Deal names are escaped so underscores render literally, and each links to SEC.
        self.assertTrue(any("[Card\\_Master Trust Series 2025-1](https://www.sec.gov/0001.htm)" in m.value
                            for m in app.markdown))

    def test_uncited_passages_shown_when_nothing_cited(self):
        result = fake_answer("Unanswerable")
        result.update(answer="The retrieved passages do not answer this.", cited=[])
        with patch("rag_pipeline.run_pipeline", return_value=result):
            app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
            app.chat_input[0].set_value("Unanswerable").run()
        self.check_render(app)
        self.assertEqual(len(app.dataframe), 0)
        self.assertFalse(any(m.value == "#### Relevant deals" for m in app.markdown))
        self.assertIn("1 other retrieved passage, not cited", [e.label for e in app.expander])
        self.assertIn(result["passages"][0]["text"], [t.value for t in app.text])

    def test_named_deal_caption(self):
        result = fake_answer("Deal question")
        result["named_deal"] = "ALLY AUTO RECEIVABLES TRUST 2024-2"
        with patch("rag_pipeline.run_pipeline", return_value=result):
            app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
            app.chat_input[0].set_value("Deal question").run()
        self.check_render(app)
        self.assertIn("Searched within ALLY AUTO RECEIVABLES TRUST 2024-2, the deal named in your question.",
                      [c.value for c in app.caption])
        # Answers without a detected deal show no such line.
        with patch("rag_pipeline.run_pipeline", side_effect=fake_answer):
            app.chat_input[0].set_value("General question").run()
        self.assertEqual(sum("Searched within" in c.value for c in app.caption), 1)

    def test_welcome_stable_within_session(self):
        app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
        choices = dict(app.session_state["welcome_content"])
        self.assertEqual(len(set(choices["questions"])), 3)
        self.assertEqual([app.button(key=f"example_{i}").label for i in range(3)], choices["questions"])
        self.assertTrue(any('style="animation: welcome-fade' in m.value for m in app.markdown))
        app.selectbox(key="filter_year").select("2025").run()
        self.check_render(app)
        self.assertEqual(app.session_state["welcome_content"], choices)
        self.assertFalse(any('style="animation: welcome-fade' in m.value for m in app.markdown))
        app.button(key="example_1").click().run()
        self.assertEqual(app.chat_input[0].value, choices["questions"][1])
        self.assertEqual(app.session_state["welcome_content"], choices)
        self.assertEqual(app.session_state["messages"], [])
        app.button(key="new_chat").click().run()
        self.assertEqual(app.session_state["welcome_content"], choices)
        self.assertFalse(any('style="animation: welcome-fade' in m.value for m in app.markdown))

    def test_stop_button_below_progress_and_no_helper_text(self):
        self.worker.side_effect = WaitingJob
        app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
        app.chat_input[0].set_value("Accidental query").run()
        self.check_render(app)
        job = app.session_state["active_query"]["job"]
        self.assertTrue(app.chat_input[0].disabled)
        status = next(m for m in app.markdown
                      if 'class="query-progress"' in m.value)
        button = app.button(key="stop_query")
        self.assertEqual(len(app.status), 0)
        self.assertEqual(button.label, "Stop generating")
        elements = list(app)
        self.assertLess(elements.index(status), elements.index(button))
        self.assertFalse(any("You can stop" in c.value for c in app.caption))
        app.run()
        self.assertEqual(self.worker.call_count, 1)
        job.finished = True  # Stop must win a completion/click race.
        app.button(key="stop_query").click().run()
        self.check_render(app)
        self.assertTrue(job.closed)
        self.assertFalse(app.chat_input[0].disabled)
        self.assertTrue(app.session_state["messages"][-1]["stopped"])
        app.run()
        self.assertEqual(len(app.session_state["messages"]), 2)
        self.worker.side_effect = CompletedJob
        with patch("rag_pipeline.run_pipeline", side_effect=fake_answer):
            app.chat_input[0].set_value("Next question").run()
        self.check_render(app)
        self.assertIn("result", app.session_state["messages"][-1])

    def test_clear_cancels_worker(self):
        self.worker.side_effect = WaitingJob
        app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
        app.chat_input[0].set_value("Slow query").run()
        job = app.session_state["active_query"]["job"]
        app.button(key="clear_conversation").click().run()
        self.check_render(app)
        self.assertTrue(job.closed)
        self.assertEqual(app.session_state["messages"], [])
        self.assertFalse(app.chat_input[0].disabled)

    def test_fresh_session_chooses_new_welcome(self):
        # A new AppTest models a reload's new session state; an ordinary run does not.
        with patch("random.choice", return_value="What can we find in the filings today?") as choice:
            with patch("random.sample", return_value=["Question one?", "Question two?", "Question three?"]) as sample:
                first = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
                self.check_render(first)
                first.run()
                self.assertEqual(choice.call_count, 1)
                self.assertEqual(sample.call_count, 1)
                fresh = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
                self.check_render(fresh)
                self.assertEqual(choice.call_count, 2)
                self.assertEqual(sample.call_count, 2)
                self.assertTrue(any('style="animation: welcome-fade' in m.value for m in fresh.markdown))


if __name__ == "__main__":
    unittest.main()
