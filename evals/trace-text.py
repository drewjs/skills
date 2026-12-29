SKIP_TEXT_KEYS = {
    "type",
    "toolName",
    "toolCallId",
    "tool_call_id",
    "id",
    "kind",
    "title",
    "status",
    "exit_code",
    "exitCode",
}


def merged_calls(calls):
    by_id = {}
    order = []
    anon = []
    for call in calls or ():
        if not isinstance(call, dict):
            continue
        cid = call.get("toolCallId") or call.get("tool_call_id") or call.get("id")
        if not cid:
            anon.append(call)
            continue
        if cid not in by_id:
            by_id[cid] = dict(call)
            order.append(cid)
            continue
        prev = by_id[cid]
        for key, value in call.items():
            if value not in (None, "", [], {}):
                prev[key] = value
    return [by_id[cid] for cid in order] + anon


def is_byte_list(value):
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, int) and 0 <= item <= 255 for item in value)
    )


def collect_text(value, parts):
    if value in (None, "", [], {}):
        return
    if isinstance(value, str):
        parts.append(value)
        return
    if isinstance(value, (bytes, bytearray)):
        parts.append(value.decode("utf-8", "replace"))
        return
    if is_byte_list(value):
        parts.append(bytes(value).decode("utf-8", "replace"))
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if key in SKIP_TEXT_KEYS:
                continue
            collect_text(item, parts)
        return
    if isinstance(value, list):
        for item in value:
            collect_text(item, parts)


def result_text(call):
    parts = []
    for key in (
        "content",
        "result",
        "output",
        "rawOutput",
        "raw_output",
        "stdout",
    ):
        collect_text(call.get(key), parts)
    return "\n".join(parts)
