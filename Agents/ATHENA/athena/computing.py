from .output import answer, verified


def trace(algorithm, values, target=None):
    frames = []
    if algorithm == "binary_search":
        if values != sorted(values) or target is None:
            raise ValueError("Binary search requires sorted values and a target.")
        lo, hi = 0, len(values) - 1
        result = None
        while lo <= hi:
            mid = (lo + hi) // 2
            frames.append(dict(lo=lo, hi=hi, mid=mid, value=values[mid]))
            if values[mid] == target:
                result = mid
                break
            if values[mid] < target:
                lo = mid + 1
            else:
                hi = mid - 1
        description = (
            "Return the middle index on equality; otherwise discard the half excluded by sorted order."
        )
        expected = result is None and target not in values or result is not None and values[result] == target
    elif algorithm == "sum":
        result = 0
        for i, value in enumerate(values):
            result += value
            frames.append(dict(index=i, value=value, total=result))
        description = "Initialize total to zero. For each item add its value to total."
        expected = result == sum(values)
    else:
        result = list(values)
        for i in range(1, len(values)):
            key = result[i]
            j = i - 1
            while j >= 0 and result[j] > key:
                result[j + 1] = result[j]
                j -= 1
            result[j + 1] = key
            frames.append(dict(inserted=key, through=i, values=result.copy()))
        description = "Insert each new key into the sorted prefix by shifting larger preceding items right."
        expected = result == sorted(values)
    if not expected:
        raise ArithmeticError("Trace did not match reference result.")
    return answer(
        f"{algorithm} result: {result}",
        data={"algorithm": algorithm, "result": result, "frames": frames, "pseudocode": description},
        steps=[description],
        checks=[verified("Final state agrees with a separate reference check.")],
    )
