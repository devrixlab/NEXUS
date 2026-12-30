# core/message_proxy.py

class HtmlMessageProxy:
    def __init__(self, message):
        self._message = message

    def __getattr__(self, name):
        attr = getattr(self._message, name)
        if callable(attr):
            def wrapped(*args, **kwargs):
                if name in ("edit", "reply", "respond", "answer") and "parse_mode" not in kwargs:
                    kwargs["parse_mode"] = "html"
                return attr(*args, **kwargs)
            return wrapped
        return attr

    def __await__(self):
        return self._message.__await__()
