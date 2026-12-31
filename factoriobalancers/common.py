import datetime
import logging
import os
import sys
from pathlib import Path
from typing import Optional

import z3

decimals_iter = 5
decimals_verif = decimals_iter - 2

diff_threshold_iter = 10 ** (-decimals_iter)
diff_threshold_verif = 10 ** (-decimals_verif)

# print extremely verbose
debug = False

output_folder = "output"

# use quantized external variables
# when true, input supplies and output demands must be of the form N/ext_var_quant_denom
use_quant_ext_vars = False
ext_var_quant_denom = 4


def setup_logger(name: Optional[str] = None):

    root_logger = logging.getLogger()

    if not root_logger.hasHandlers():

        if debug:
            root_logger.setLevel(logging.DEBUG)
        else:
            root_logger.setLevel(logging.INFO)

        fmt = logging.Formatter("%(asctime)s: %(name)s: %(levelname)s: %(message)s")

        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setLevel(logging.INFO)
        # stream_handler.setFormatter(fmt)

        os.makedirs(output_folder, exist_ok=True)
        log_path = (
            Path(output_folder)
            / f"main_out_{datetime.datetime.now():%Y%m%d_%H%M%S}_{os.getpid()}.txt"
        )

        fh = logging.FileHandler(log_path, mode="w+")
        fh.setFormatter(fmt)

        root_logger.addHandler(stream_handler)
        root_logger.addHandler(fh)

    return logging.getLogger(name)


logger = setup_logger(__name__)


def clear_output_folder():
    if not Path.exists(Path(output_folder)):
        return
    for item in os.listdir(output_folder):
        if item.startswith("main_out_") and item.endswith(".txt"):
            continue
        os.remove(os.path.join(output_folder, item))


def term_str(name, frac: float) -> str:

    if name is None:
        name = ""

    name = str(name)

    if frac < diff_threshold_verif:
        return ""
    if frac == 1:
        return name if name != "" else "1"

    for numerator_candidate in range(1, 10):
        logger.debug(f"numerator_candidate: {numerator_candidate}")
        denominator_candidate = int(numerator_candidate / frac + 0.5)
        logger.debug(f"denominator_candidate: {denominator_candidate}")

        if denominator_candidate == 0:
            continue

        if 1.0 / denominator_candidate < diff_threshold_verif * 100:
            logger.debug("Denominator candidate too small")
            continue

        diff = abs(frac - numerator_candidate * 1.0 / denominator_candidate)
        logger.debug(f"diff: {diff}; diff_threshold_verif: {diff_threshold_verif}")

        if diff < diff_threshold_verif:
            logger.debug("fraction!")
            other_diff = abs(numerator_candidate / frac - denominator_candidate)
            logger.debug(f"diff the other way: {other_diff}")
            if numerator_candidate == denominator_candidate:
                return name if name != "" else "1"
            if name == "":
                return (
                    f"{numerator_candidate}/{denominator_candidate}"
                    if denominator_candidate != 1
                    else f"{numerator_candidate}"
                )
            if numerator_candidate == 1:
                num_str = name if name != "" else "1"
                return (
                    f"{num_str}/{denominator_candidate}"
                    if denominator_candidate != 1
                    else f"{num_str}"
                )
            return (
                f"{numerator_candidate}{name}/{denominator_candidate}"
                if denominator_candidate != 1
                else f"{numerator_candidate}{name}"
            )

    logger.debug("no fraction")
    frac_str = f"{frac:.{decimals_verif}f}"
    return f"{frac_str}*{name}" if name != "" else frac_str


def frac_str(frac: float) -> str:
    return term_str("", frac)


def z3realMin(a: z3.ArithRef, b: z3.ArithRef) -> z3.ArithRef:
    return z3.If(a < b, a, b)


def z3realMax(a: z3.ArithRef, b: z3.ArithRef) -> z3.ArithRef:
    return z3.If(a < b, b, a)


def z3RealBound(arg: z3.ArithRef, min: z3.ArithRef, max: z3.ArithRef) -> z3.ArithRef:
    return z3realMax(min, z3realMin(arg, max))


def nested_objs_eq(a, b) -> bool:

    logger.debug("nested_objs_eq called")
    logger.debug(f"a ({type(a)}) = {a}")
    logger.debug(f"b ({type(b)}) = {b}")

    if type(a) is not type(b):
        logger.debug(f"{type(a)=} is not {type(b)=}")
        return False

    if isinstance(a, dict):
        return dicts_eq(a, b)

    if isinstance(a, list):
        return lists_eq(a, b)

    if a == b:
        return True

    logger.debug(f"{a} != {b}")

    return False


def dicts_eq(a: dict, b: dict) -> bool:

    logger.debug("dicts_eq called")
    logger.debug(f"a = {a}")
    logger.debug(f"b = {b}")

    if type(a) is not type(b):
        logger.debug(f"{type(a)=} is not {type(b)=}")
        return False

    if not isinstance(a, dict):
        logger.debug(f"{type(a)=} is not dict")
        return False

    for k, v in a.items():
        if k not in b:
            logger.debug(f"{k=} not in b")
            return False
        if not nested_objs_eq(v, b[k]):
            return False

    return True


def lists_eq(a: list, b: list) -> bool:
    logger.debug("lists_eq called")
    logger.debug(f"a = {a}")
    logger.debug(f"b = {b}")

    if type(a) is not type(b):
        logger.debug(f"{type(a)=} is not {type(b)=}")
        return False
    if not isinstance(a, list):
        logger.debug(f"{type(a)=} is not list")
        return False

    for ia, ib in zip(a, b):
        if type(ia) is not type(ib):
            logger.debug(f"{type(ia)=} is not {type(ib)=}")
            return False
        if not nested_objs_eq(ia, ib):
            return False

    return True


def is_pow_2(n: int) -> bool:
    return n & (n - 1) == 0 and n != 0
