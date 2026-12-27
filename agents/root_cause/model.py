"""Asks the model of any provider: keeps the limits, counts what was used, and checks the form of the answer."""

import time

from pydantic import BaseModel, ValidationError

from root_cause.connections import Cancelled, connect
from settings import Config


class WrongAnswer(Exception):
    """The answer has the wrong form. It uses up a round."""


class Model:
    def __init__(self, config: Config, budget_usd: float, seconds: float, connection=None):
        self.config = config
        self.connection = connection or connect(config)
        self.budget = budget_usd
        self.seconds = seconds
        self.deadline = time.monotonic() + seconds
        self.calls: list[dict] = []

    @property
    def spent(self) -> float:
        return sum(call["costUsd"] or 0 for call in self.calls)

    def ask[T: BaseModel](self, instructions: str, request: str, answer: type[T]) -> T:
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise Cancelled("The time limit is reached")
        # A provider may check a limit only after its answer, so a call that probably won't fit is not started.
        expected = max((call["costUsd"] or 0 for call in self.calls), default=0)
        if self.budget - self.spent < max(expected, 0.01):
            raise Cancelled("The cost limit is reached")
        # The cost stays None when a call is ended before it reports one.
        call = {"seconds": 0.0, "costUsd": None, "tokens": None}
        self.calls.append(call)
        started = time.monotonic()
        try:
            reply = self.connection.send(instructions, request, answer.model_json_schema(), left, self.budget - self.spent)
        finally:
            call["seconds"] = round(time.monotonic() - started, 1)
        call.update(model=reply.model, costUsd=reply.cost, tokens=reply.tokens)

        if reply.failed:
            raise Cancelled(f"The model call failed: {reply.failed}")
        if reply.cost is None:
            raise Cancelled("The cost of the answer is not known, so the cost limit cannot be kept")
        try:
            return answer.model_validate(reply.data)
        except ValidationError as error:
            raise WrongAnswer(f"The answer did not have the required format: {error}") from error
