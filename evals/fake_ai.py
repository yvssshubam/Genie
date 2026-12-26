"""Plays the AI for a try without any quota. It knows only the texts in searches.py.

It shows that the script works. Its results say nothing about a real AI.
"""

import json
import re
from uuid import uuid4

from pydantic_ai.messages import ModelRequest, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from evals.searches import QUANTITIES, SEARCHES

OFFERED = re.compile(r"Dish (\d) that you offered: .*?\(dish_id (\w+),")
MEANT = re.compile(r"the person means dish (\d)")
WANTED = re.compile(r"They want (\d+) of the next dish")


async def answer(messages, info):
    parts = [part for one in messages if isinstance(one, ModelRequest) for part in one.parts]
    said = [part.content for part in parts if isinstance(part, UserPromptPart)]
    if isinstance(parts[-1], ToolReturnPart):
        yield "That is all I found."
        return
    note = info.instructions or ""
    if meant := MEANT.search(note):
        dish_id = dict(OFFERED.findall(note))[meant[1]]
        numbers = [QUANTITIES[text] for text in said if text in QUANTITIES]
        call = {"dish_id": dish_id, "quantity": (numbers or [1])[-1], "order_complete": True}
        name = "add_to_cart"
    else:
        ours = {"add_it_now": False, "last_search": "new", "swap_out": "", "feeling": "none"}
        if "light" in said[-1]:
            ours["feeling"] = "light"
        call = SEARCHES.get(said[-1], {}) | ours
        name = "search_restaurants"
    yield {
        0: DeltaToolCall(name=name, json_args=json.dumps(call), tool_call_id=uuid4().hex),
    }


def fake_model() -> FunctionModel:
    return FunctionModel(stream_function=answer)
