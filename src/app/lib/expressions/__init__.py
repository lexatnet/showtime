class ContextInvalidKeyTypeException(Exception):
    pass


class ContextKeyAlreadyTakenException(Exception):
    pass


class ContextInvalidValueException(Exception):
    pass


class ContextValue:
    def __init__(self, adapter: str | int | float, value) -> None:
        self._value = value
        self._adapter = adapter

    def __call__(self):
        return self._adapter(self._value)


class Context:
    def __init__(self) -> None:
        self.store = {}

    def add(self, key, value):
        if not isinstance(key, str):
            raise ContextInvalidKeyTypeException("Only string keys allowed")

        value_types = [str, int, float, ContextValue]
        if not any([isinstance(value, t) for t in value_types]):
            raise ContextInvalidValueException(f"Only {value_types} values allowed")

        if key in self.store.keys():
            raise ContextKeyAlreadyTakenException(f"Key {key} already taken")

        self.store[key] = value

    def get(self, key):
        if not isinstance(key, str):
            raise ContextInvalidKeyTypeException("Only string keys allowed")
        if key not in self.store.keys():
            return None
        value = self.store[key]
        if isinstance(value, ContextValue):
            return value()
        return value

    def __iter__(self):
        return iter(self.store)

    def items(self):
        return self.store.items()

    # def __next__(self):
    #     #
    #     raise StopIteration


class Expression:
    def __init__(self, definition: str) -> None:
        self._definition = definition
        self._code = compile(self._definition, "<string>", "eval")

    def eval(self, context: dict):
        for name in self._code.co_names:
            if name not in context:
                raise NameError(f"The use of '{name}' is not allowed")

        return eval(self._code, {"__builtins__": {}}, context)
    
    def exec(self, context: dict):
        for name in self._code.co_names:
            if name not in context:
                raise NameError(f"The use of '{name}' is not allowed")

        return exec(self._code, {"__builtins__": {}}, context)

class Script:
    def __init__(self, definition: str) -> None:
        self._definition = definition
        self._code = compile(self._definition, "<string>", "exec")
    
    def exec(self, context: dict):
        for name in self._code.co_names:
            if name not in context:
                raise NameError(f"The use of '{name}' is not allowed")

        return exec(self._code, {"__builtins__": {}}, context)
