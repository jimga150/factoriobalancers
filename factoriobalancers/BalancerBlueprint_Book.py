import datetime
from pathlib import Path
import time

from factoriobalancers import BalancerNetwork_Book
from factoriobalancers import common
from factoriobalancers.BPEntity import (
    BeltLevel,
    BLExpress,
    BLBelt,
    BPEntity,
    Direction,
    IOType,
)
from factoriobalancers import BalancerBlueprint

logger = common.setup_logger(__name__)


blueprint_book_folder = Path("blueprint_book")

interchange_folder = blueprint_book_folder / "interchanges"
balancer_folder = blueprint_book_folder / "balancers"
tap_folder = blueprint_book_folder / "taps"
test_bp_folder = blueprint_book_folder / "testing"

all_blueprint_folders = [
    interchange_folder,
    balancer_folder,
    tap_folder,
    test_bp_folder,
]


def get_blueprint_strs_from(folder: Path) -> dict[str, str]:
    blueprint_strs = {}

    for bp_file in folder.glob("*.txt"):
        bp_name = bp_file.stem
        with open(bp_file, "r", encoding="utf-8") as f:

            bp_str = f.read().strip()

            if bp_name in blueprint_strs:
                logger.warning(f"Duplicate blueprint name: {bp_name}")

            blueprint_strs[bp_name] = bp_str

    return blueprint_strs


def get_all_blueprint_strs() -> dict[str, dict[str, str]]:
    blueprint_folders = {}

    for folder in all_blueprint_folders:
        blueprint_strs = get_blueprint_strs_from(folder)
        blueprint_folders[folder] = blueprint_strs

    return blueprint_folders


balancer_blueprint_strs: dict[str, str] = dict()


def make_NxN(
    num_ios: int,
    level: BeltLevel = BLExpress,
    tu: bool = False,
    group_inputs: bool = False,
    group_outputs: bool = False,
    prove: bool = False,
    force_inline: bool = False,
) -> BalancerBlueprint.BalancerBlueprint:

    max_sat_n = 4

    start = time.time()

    logger.debug(f"Generating {num_ios}x{num_ios} {'TU ' if tu else ''}balancer")

    cached_bp_name = f"{num_ios}x{num_ios}_{level.name}"

    global balancer_blueprint_strs

    if len(balancer_blueprint_strs) == 0:
        balancer_blueprint_strs = get_blueprint_strs_from(balancer_folder)

    if cached_bp_name in balancer_blueprint_strs:
        logger.debug(f"Found cached blueprint for {cached_bp_name}")
        ans = BalancerBlueprint.BalancerBlueprint.from_bp_str(
            balancer_blueprint_strs[cached_bp_name]
        )
        ans.rotate_to(Direction.RIGHT)
        if tu and num_ios > 2:
            ans = BalancerBlueprint.BalancerBlueprint.combine_balancers_endtoend(ans)
    elif num_ios <= max_sat_n:
        ans = BalancerBlueprint.BalancerBlueprint.from_balancer_network(
            BalancerNetwork_Book.make_NxN(num_ios, tu),
            level,
            group_inputs,
            group_outputs,
            force_inline=force_inline,
        )
    elif num_ios % 2 == 0:
        if tu and num_ios > 2:
            # TU even

            # make upstream nxn, always group outputs
            upstream = make_NxN(
                num_ios // 2,
                level,
                tu=False,
                group_inputs=group_inputs,
                group_outputs=False,  # outputs will be grouped by combine_sidebyside
                prove=False,
                force_inline=force_inline,
            )
            upstream = BalancerBlueprint.BalancerBlueprint.combine_balancers_sidebyside(
                upstream, group_inputs
            )

            # make downstream nxn, always group inputs
            downstream = make_NxN(
                num_ios // 2,
                level,
                tu=False,
                group_inputs=False,  # inputs will be grouped by combine_sidebyside by arg
                group_outputs=False,  # outputs will be grouped by combine_sidebyside regardless
                prove=False,
                force_inline=force_inline,
            )
            downstream = BalancerBlueprint.BalancerBlueprint.combine_balancers_sidebyside(
                downstream, True
            )

            ans = BalancerBlueprint.BalancerBlueprint.combine_balancers_endtoend(
                upstream, downstream
            )

        else:
            # non-TU even
            ans = make_NxN(
                num_ios // 2,
                level,
                tu=False,
                group_inputs=group_inputs,
                group_outputs=group_outputs,
                prove=False,
                force_inline=force_inline,
            )
            ans = BalancerBlueprint.BalancerBlueprint.combine_balancers_sidebyside(
                ans, group_inputs
            )
    else:
        # odd, pass tu on to even call and loopback
        ans = make_NxN(
            num_ios + 1,
            level,
            tu=tu,
            group_inputs=group_inputs,
            group_outputs=group_outputs,
            prove=False,
            force_inline=force_inline,
        )

        ans.loopback_ios(1)

    td_str = str(datetime.timedelta(seconds=(time.time() - start)) // 1000000 * 1000000)
    logger.debug(f"Generated {num_ios}x{num_ios} balancer in {td_str}")

    if prove:
        ans.prove_regular()
        if tu:
            ans.prove_tu()

    return ans


def make_NxM(
    num_inputs: int,
    num_outputs: int,
    level: BeltLevel = BLExpress,
    tu: bool = False,
    group_inputs: bool = False,
    group_outputs: bool = False,
    prove: bool = False,
) -> BalancerBlueprint.BalancerBlueprint:

    start = time.time()

    logger.debug(f"Generating {num_inputs}x{num_outputs} {'TU ' if tu else ''}balancer")

    max_sat_n_tu = 3
    max_sat_n_non_tu = 4

    if (max(num_inputs, num_outputs) <= max_sat_n_non_tu and (not tu)) or (
        max(num_inputs, num_outputs) <= max_sat_n_tu and tu
    ):
        ans = BalancerBlueprint.BalancerBlueprint.from_balancer_network(
            BalancerNetwork_Book.make_NxM(num_inputs, num_outputs, tu),
            level,
            group_inputs=group_inputs,
            group_outputs=group_outputs,
        )
    elif num_inputs == num_outputs:
        ans = make_NxN(
            num_inputs,
            level=level,
            tu=tu,
            group_inputs=group_inputs,
            group_outputs=group_outputs,
            prove=False,
        )
    else:

        if num_inputs == 1 or num_outputs == 1:
            upstream_tu = False
            downstream_tu = False
        elif num_inputs > num_outputs:
            upstream_tu = tu
            downstream_tu = False
        else:
            upstream_tu = False
            downstream_tu = tu

        upstream = make_NxN(
            num_inputs,
            level=level,
            group_inputs=group_inputs,
            group_outputs=True,
            tu=upstream_tu,
        )
        downstream = make_NxN(
            num_outputs,
            level,
            group_inputs=True,
            group_outputs=group_outputs,
            tu=downstream_tu,
        )
        ans = BalancerBlueprint.BalancerBlueprint.combine_balancers_endtoend(upstream, downstream)

    td_str = str(datetime.timedelta(seconds=(time.time() - start)) // 1000000 * 1000000)
    logger.debug(f"Generated {num_inputs}x{num_outputs} balancer in {td_str}")

    if prove:
        ans.prove_regular()
        if tu:
            ans.prove_tu()

    return ans


def get_tap(io_type: IOType, num_ios: int) -> BalancerBlueprint.BalancerBlueprint:

    if num_ios <= 16:
        fpath = tap_folder / f"in_tap_{num_ios}.txt"
        ans = BalancerBlueprint.BalancerBlueprint.from_file(fpath)
        if io_type == IOType.OUTPUT:
            ans.reverse()
        return ans

    sub_tap_n = num_ios - 16
    sub_tap_bp = get_tap(io_type, sub_tap_n)

    # add passovers to top
    right_belt = make_belt(Direction.RIGHT, BLBelt)
    pover_entity_grid: BalancerBlueprint.EntityGrid = [[right_belt for _ in range(sub_tap_bp.width)] for _ in range(16)]
    pover_bp = BalancerBlueprint.BalancerBlueprint.from_entity_grid(pover_entity_grid)

    tap_right_half = BalancerBlueprint.BalancerBlueprint.combine_raw_tb(pover_bp, sub_tap_bp)

    # add 16 tap of whatever layout needed to get started

    # get 16 tap preamble (need its overhang count to determine if we need this)
    fpath = tap_folder / "in_tap_16_ugnd_preamble.txt"
    tap_16_ugnd_preamble_bp = BalancerBlueprint.BalancerBlueprint.from_file(fpath)
    if io_type == IOType.OUTPUT:
        tap_16_ugnd_preamble_bp.reverse()

    preamble_overhang = tap_16_ugnd_preamble_bp.height - 16

    if sub_tap_n > preamble_overhang:

        # stack preamble, extensions, then a cap

        # get 16 tap underground extension
        fpath = tap_folder / "in_tap_16_ext.txt"
        tap_ugnd_ext_bp = BalancerBlueprint.BalancerBlueprint.from_file(fpath)
        if io_type == IOType.OUTPUT:
            tap_ugnd_ext_bp.reverse()

        # how many of these will we need
        tiles_to_bottom = num_ios - tap_16_ugnd_preamble_bp.height
        num_exts = tiles_to_bottom // tap_ugnd_ext_bp.height

        ext_cap_n = tiles_to_bottom % tap_ugnd_ext_bp.height
        if ext_cap_n == 0:
            # last one will be the cap, reduce extensions by 1
            ext_cap_n = 6
            num_exts -= 1

        # build extensions onto bottom of preamble
        tap_left_half = tap_16_ugnd_preamble_bp

        for _ in range(num_exts):
            tap_left_half = BalancerBlueprint.BalancerBlueprint.combine_raw_tb(tap_left_half, tap_ugnd_ext_bp)

        # tack cap onto the end of that
        fpath = tap_folder / f"in_tap_16_ext_cap_{ext_cap_n}.txt"
        tap_ugnd_ext_cap_bp = BalancerBlueprint.BalancerBlueprint.from_file(fpath)
        if io_type == IOType.OUTPUT:
            tap_ugnd_ext_cap_bp.reverse()

        tap_left_half = BalancerBlueprint.BalancerBlueprint.combine_raw_tb(tap_left_half, tap_ugnd_ext_cap_bp)

    else:
        # get 16 tap extended to small count
        fpath = tap_folder / f"in_tap_16_ext_{sub_tap_n}.txt"
        tap_left_half = BalancerBlueprint.BalancerBlueprint.from_file(fpath)
        if io_type == IOType.OUTPUT:
            tap_left_half.reverse()

    return BalancerBlueprint.BalancerBlueprint.combine_raw_lr(tap_left_half, tap_right_half)


def make_1x1(level: BeltLevel = BLExpress) -> BalancerBlueprint.BalancerBlueprint:

    belt_entity = make_belt(Direction.RIGHT, level)

    logger.debug(f"created belt entity: {belt_entity}")

    entity_grid = [[belt_entity, belt_entity]]

    return BalancerBlueprint.BalancerBlueprint.from_entity_grid(entity_grid)


def make_belt(direction: Direction, level: BeltLevel = BLExpress) -> BPEntity:

    belt_dict = {
        "entity_number": 1,
        "name": f"{level.prefix()}{BPEntity.NAME_BELT}",
        "position": {"x": 0.5, "y": 0.5},
    }

    belt_entity = BPEntity(entity=belt_dict)

    # manually guarantee direction
    belt_entity.direction = direction

    return belt_entity


def make_splitter_head(direction: Direction, level: BeltLevel = BLExpress) -> BPEntity:

    belt_dict = {
        "entity_number": 1,
        "name": f"{level.prefix()}{BPEntity.NAME_SPLITTER}",
        "position": {"x": 0.5, "y": 0.5},
    }

    belt_entity = BPEntity(entity=belt_dict)

    # manually guarantee direction
    belt_entity.direction = direction

    return belt_entity
