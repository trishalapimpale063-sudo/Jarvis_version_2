"""Summarize observations recorded by the engineering tools."""


def summarize(name, data):
    if name == "repository_scan":
        return f"Indexed {data['files']} files. Found {len(data['entries'])} entry points and {len(data['tests'])} test files."
    if name == "architecture":
        issues = data["findings"]
        return (
            issues[0]["text"]
            if issues
            else f"Found {len(data['edges'])} local import relationships across {data['overview']['files']} indexed files."
        )
    if name == "quality":
        rows = data["observations"]
        return f"Recorded {data['total']} observations. {sum(r.get('classification') == 'likely unused' for r in rows)} displayed private symbols have no identified reference."
    if name == "verify":
        return f"Regression assertions: {data['passed']} passed, {data['failed']} failed, {data['blocked']} blocked. Skipped {len(data['skipped_files'])} unsupported test files."
    if name == "propose":
        patches = data.get("patches", [])
        return (
            f"Review the targeted diff for {patches[0]['path']}."
            if patches
            else "An implementation plan or more evidence is needed before applying a change."
        )
    if name == "debug":
        rows = data["findings"]
        if rows:
            first = rows[0]
            return f"{first['file']}:{first['line']} - {first['text']}"
        if "traceback" in data:
            return (
                "The supplied traceback suggests a "
                + data["traceback"]["category"]
                + " failure. Reproduction is pending."
            )
        return "No supported assertion reproduced the reported failure."
    if name == "storage":
        return f"Inventoried {data['bytes']:,} bytes in {data['files']} eligible files and found {len(data['duplicates'])} duplicate-content groups."
    if name == "dependencies":
        return f"Inspected {len(data['manifests'])} dependency manifests and recorded {len(data['issues'])} items for review."
    if name == "contracts":
        return f"Found {len(data['observations'])} potential contract or documentation mismatches."
    if name == "apply_patch":
        return f"Applied the approved edit to {data['path']}. Checkpoint {data['checkpoint']}."
    if name == "rollback":
        return f"Restored {data['path']} and verified its original digest."
    if name == "profile":
        return f"Indexed {data['files']} files in {1000 * data['index_wall_seconds']:.2f} ms with {data['summary_cache_hits']} cached summaries."
    if name == "documentation":
        return (
            "Generated a repository guide from discovered entry points, build files, tests and routes."
        )
    if name == "plan":
        return (
            "Prepared a change plan covering "
            + (", ".join(data["candidate_files"]) or "the stated objective")
            + "."
        )
    return None
