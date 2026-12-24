import datetime
import time

from factoriobalancers import BalancerNetwork_Book
from factoriobalancers import common
from factoriobalancers.BPEntity import BeltLevel, BLExpress, BPEntity, Direction
from factoriobalancers import BalancerBlueprint

logger = common.setup_logger(__name__)


def make_NxN(
    num_ios: int,
    level: BeltLevel = BLExpress,
    group_inputs: bool = False,
    group_outputs: bool = False,
    prove_regular: bool = False,
) -> BalancerBlueprint.BalancerBlueprint:

    start = time.time()

    logger.debug(f"Generating {num_ios}x{num_ios} balancer")

    if num_ios < 5:
        ans = BalancerBlueprint.BalancerBlueprint.from_network(
            BalancerNetwork_Book.make_NxN(num_ios), level, group_inputs, group_outputs
        )
    else:
        # find the lowest even number A that is greater than or equal to num_ios
        # Make an AxA balancer, use that as a baseline
        # this will consist of two A/2 size balancers combined side by side
        A = num_ios
        if num_ios % 2:
            A += 1

        ans = make_NxN(int(A / 2))

        ans = BalancerBlueprint.BalancerBlueprint.combine_sidebyside(ans, group_inputs)

        # loopback remaining I/Os
        ans.loopback_ios(A - num_ios)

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
