"""Strict parsing of untrusted request data."""
import dataclasses
import math


class ValidationError(ValueError):
    pass


class NotFoundError(LookupError):
    pass


def integer(value, name, lo=None, hi=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
        raise ValidationError(f"{name} must be an integer")
    value = int(value)
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        raise ValidationError(f"{name} must be between {lo} and {hi}")
    return value


def number(value, name, lo=None, hi=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValidationError(f"{name} must be a finite number")
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        raise ValidationError(f"{name} must be between {lo} and {hi}")
    return float(value)


def mapping(value, name):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValidationError(f"{name} must be an object")
    return value


def seeds(value, name):
    if not isinstance(value, list) or not 1 <= len(value) <= 20:
        raise ValidationError(f"{name} must be a list of 1-20 integers")
    out = [integer(v, name, 0, 2**31 - 1) for v in value]
    if len(set(out)) != len(out):
        raise ValidationError(f"{name} must not contain duplicates")
    return out


def dataclass_from(cls, data, name):
    """Build a parameter dataclass, rejecting unknown keys and wrong types, then validate ranges."""
    data = mapping(data, name)
    fields = {f.name: f for f in dataclasses.fields(cls)}
    unknown = set(data) - set(fields)
    if unknown:
        raise ValidationError(f"unknown {name} field(s): {', '.join(sorted(unknown))}")
    kwargs = {}
    for key, value in data.items():
        default = fields[key].default
        if isinstance(default, int):
            kwargs[key] = integer(value, f"{name}.{key}", -(2**31), 2**31) if key != "seed" else integer(value, f"{name}.seed", 0, 2**31 - 1)
        else:
            kwargs[key] = number(value, f"{name}.{key}")
    obj = cls(**kwargs)
    try:
        obj.validate()
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    return obj
