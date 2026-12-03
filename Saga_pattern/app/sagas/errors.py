"""Errors raised by Saga steps and workflow execution."""


class SagaStepError(Exception):
    """A forward step failed and the Saga should begin compensation."""


class CompensationError(Exception):
    """A compensation could not complete within its retry policy."""