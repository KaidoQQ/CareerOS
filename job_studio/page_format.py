"""Lossless opt-in tabular responses for bounded HTTP/MCP pages."""


def encode(page, layout, key="items"):
    if layout == "objects":
        return page
    if layout != "rows":
        raise ValueError("Use layout objects or rows")
    values = page[key]
    # Queue outcomes are optional. Missing trailing cells stay absent while
    # explicit nulls remain null. Never conflate a missing key with a null.
    columns = list(dict.fromkeys(k for item in values for k in item))
    columns.sort(key=lambda k: any(k not in item for item in values))
    rows = []
    for item in values:
        keys = columns[:len(item)]
        if any(k not in item for k in keys):
            raise ValueError("Mixed fields require layout objects")
        rows.append([item[k] for k in keys])
    return {**{k: v for k, v in page.items() if k != key}, "columns": columns, "rows": rows}
