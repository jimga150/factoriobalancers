from factoriobalancers import BalancerNetwork_Book
from factoriobalancers import common
from factoriobalancers.BPEntity import BeltLevel, BLExpress, BPEntity, Direction
from factoriobalancers import BalancerBlueprint

logger = common.setup_logger(__name__)

def make_NxN(num_ios: int, level: BeltLevel = BLExpress, group_inputs: bool = False, group_outputs: bool = False) -> BalancerBlueprint.BalancerBlueprint:
    if num_ios < 5:
        return BalancerBlueprint.BalancerBlueprint.from_network(BalancerNetwork_Book.make_NxN(num_ios), level, group_inputs, group_outputs)

    # find the lowest even number A that is greater than or equal to num_ios
    # Make an AxA balancer, use that as a baseline
    # this will consist of two A/2 size balancers combined side by side
    A = num_ios
    if num_ios % 2:
        A += 1

    ans = make_NxN(int(A / 2))

    ans = BalancerBlueprint.BalancerBlueprint.combine_sidebyside(ans, group_inputs, group_outputs)

    # loopback remaining I/Os
    ans.loopback_ios(A - num_ios)

    return ans

def make_NxM(num_inputs: int, num_outputs: int, level: BeltLevel = BLExpress, group_inputs: bool = False, group_outputs: bool = False) -> BalancerBlueprint.BalancerBlueprint:

    if max(num_inputs, num_outputs) < 5:
        return BalancerBlueprint.BalancerBlueprint.from_network(
            BalancerNetwork_Book.make_NxM(num_inputs, num_outputs),
            level,
            group_inputs=group_inputs,
            group_outputs=group_outputs
        )

    if num_inputs == num_outputs:
        return make_NxN(num_inputs, level=level, group_inputs=group_inputs, group_outputs=group_outputs)

    upstream = make_NxN(num_inputs, level=level, group_inputs=group_inputs, group_outputs=True)
    downstream = make_NxN(num_outputs, level, group_inputs=True, group_outputs=group_outputs)

    ans = BalancerBlueprint.BalancerBlueprint.combine_endtoend(upstream, downstream)

    return ans

def make_1x1(level: BeltLevel = BLExpress) -> BalancerBlueprint.BalancerBlueprint:

    belt_entity = make_right_belt(level)

    logger.debug(f"created belt entity: {belt_entity}")

    entity_grid = [[belt_entity, belt_entity]]

    return BalancerBlueprint.BalancerBlueprint.from_entity_grid(entity_grid)

def make_right_belt(level: BeltLevel = BLExpress) -> BPEntity:

    belt_dict = {
        "entity_number": 1,
        "name": f"{level.prefix()}transport-belt",
        "position": {
            "x": 0.5,
            "y": 0.5
        }
    }

    belt_entity = BPEntity(entity=belt_dict)

    # manually guarantee direction
    belt_entity.direction = Direction.RIGHT

    return belt_entity