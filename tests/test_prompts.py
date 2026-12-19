from gui import prompts


def test_rules_are_the_part_below_the_human_instructions():
    rules = prompts.load_rules()
    assert "このファイルの使い方" not in rules          # for humans: not pasted
    assert "Copilotのチャットを開きます" not in rules
    assert rules.startswith("タイミングチャート定義ファイルを生成してください")
    assert "\n---\n" not in rules


def test_rules_document_the_whole_builder_api():
    rules = prompts.load_rules()
    for builder in ("### Chart(title)", "c.clock(", "c.digital(", "c.analog(",
                    "c.dac(", "c.add("):
        assert builder in rules


def test_text_without_marker_is_used_as_a_whole():
    assert prompts.rules_from_text("just rules\n") == "just rules\n"


def test_marker_must_be_a_line_of_its_own():
    text = "above --- not a marker\n\nrules here\n"
    assert prompts.rules_from_text(text) == text.strip() + "\n"


def test_new_chart_message_puts_the_description_first():
    message = prompts.new_chart_message("  クロックは周期 1 ms。  ", "RULES")
    assert message == "クロックは周期 1 ms。\n\nRULES\n"


def test_fix_message_has_rules_error_and_code():
    message = prompts.fix_message("CODE", "clock 'clk': period must be > 0", "RULES")
    assert message.startswith("RULES")
    assert "エラーを修正" in message
    assert "clock 'clk': period must be > 0" in message
    assert "```python\nCODE\n```" in message
    assert message.count("```") == 2


def test_change_message_has_rules_request_and_code():
    message = prompts.change_message("CODE", "周期を 1 ms にして", "RULES")
    assert message.startswith("RULES")
    assert "変更" in message and "周期を 1 ms にして" in message
    assert "```python\nCODE\n```" in message
