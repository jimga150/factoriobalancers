import datetime
from pathlib import Path
import time

from factoriobalancers import BalancerNetwork_Book
from factoriobalancers import common
from factoriobalancers.BPEntity import BeltLevel, BLExpress, BPEntity, Direction
from factoriobalancers import BalancerBlueprint

logger = common.setup_logger(__name__)


blueprint_book_folder = Path("blueprint_book")

interchange_folder = blueprint_book_folder / "interchanges"
balancer_folder = blueprint_book_folder / "balancers"
test_bp_folder = blueprint_book_folder / "tests"

all_blueprint_folders = [
    interchange_folder,
    balancer_folder,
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
    group_inputs: bool = False,
    group_outputs: bool = False,
    prove_regular: bool = False,
    force_inline: bool = False,
) -> BalancerBlueprint.BalancerBlueprint:

    max_sat_n = 4

    start = time.time()

    logger.debug(f"Generating {num_ios}x{num_ios} balancer")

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
    elif num_ios <= max_sat_n:
        ans = BalancerBlueprint.BalancerBlueprint.from_network(
            BalancerNetwork_Book.make_NxN(num_ios),
            level,
            group_inputs,
            group_outputs,
            force_inline=force_inline,
        )
    elif num_ios % 2 == 0:
        ans = make_NxN(num_ios // 2, level, group_inputs, group_outputs, False, force_inline)
        ans = BalancerBlueprint.BalancerBlueprint.combine_sidebyside(ans, group_inputs)
    else:
        ans = make_NxN(num_ios + 1, level, group_inputs, group_outputs, False, force_inline)

        # loopback remaining I/Os
        ans.loopback_ios(1)

    td_str = str(datetime.timedelta(seconds=(time.time() - start)) // 1000000 * 1000000)
    logger.debug(f"Generated {num_ios}x{num_ios} balancer in {td_str}")

    if prove_regular:
        ans.prove_regular()

    return ans


def make_NxM(
    num_inputs: int,
    num_outputs: int,
    level: BeltLevel = BLExpress,
    group_inputs: bool = False,
    group_outputs: bool = False,
    prove_regular: bool = False,
) -> BalancerBlueprint.BalancerBlueprint:

    start = time.time()

    logger.debug(f"Generating {num_inputs}x{num_outputs} balancer")

    if max(num_inputs, num_outputs) < 5:
        ans = BalancerBlueprint.BalancerBlueprint.from_network(
            BalancerNetwork_Book.make_NxM(num_inputs, num_outputs),
            level,
            group_inputs=group_inputs,
            group_outputs=group_outputs,
        )
    elif num_inputs == num_outputs:
        ans = make_NxN(
            num_inputs,
            level=level,
            group_inputs=group_inputs,
            group_outputs=group_outputs,
            prove_regular=False,
        )
    else:
        upstream = make_NxN(
            num_inputs, level=level, group_inputs=group_inputs, group_outputs=True
        )
        downstream = make_NxN(
            num_outputs, level, group_inputs=True, group_outputs=group_outputs
        )
        ans = BalancerBlueprint.BalancerBlueprint.combine_endtoend(upstream, downstream)

    td_str = str(datetime.timedelta(seconds=(time.time() - start)) // 1000000 * 1000000)
    logger.debug(f"Generated {num_inputs}x{num_outputs} balancer in {td_str}")

    if prove_regular:
        ans.prove_regular()

    return ans


def make_1x1(level: BeltLevel = BLExpress) -> BalancerBlueprint.BalancerBlueprint:

    belt_entity = make_right_belt(level)

    logger.debug(f"created belt entity: {belt_entity}")

    entity_grid = [[belt_entity, belt_entity]]

    return BalancerBlueprint.BalancerBlueprint.from_entity_grid(entity_grid)


def make_right_belt(level: BeltLevel = BLExpress) -> BPEntity:

    belt_dict = {
        "entity_number": 1,
        "name": f"{level.prefix()}{BPEntity.NAME_BELT}",
        "position": {"x": 0.5, "y": 0.5},
    }

    belt_entity = BPEntity(entity=belt_dict)

    # manually guarantee direction
    belt_entity.direction = Direction.RIGHT

    return belt_entity


def make_right_splitter(level: BeltLevel = BLExpress) -> BPEntity:

    belt_dict = {
        "entity_number": 1,
        "name": f"{level.prefix()}{BPEntity.NAME_SPLITTER}",
        "position": {"x": 0.5, "y": 0.5},
    }

    belt_entity = BPEntity(entity=belt_dict)

    # manually guarantee direction
    belt_entity.direction = Direction.RIGHT

    return belt_entity
