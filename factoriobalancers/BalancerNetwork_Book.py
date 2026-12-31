from enum import Enum

from factoriobalancers import common
from factoriobalancers.BalancerNetwork import BalancerNetwork
from factoriobalancers.Belt import Belt
from factoriobalancers.Node import Node

logger = common.setup_logger(__name__)


class BalancerClass(Enum):
    REGULAR = 0
    TU = 1
    UNIVERSAL = 2

    def __str__(self):
        if self == BalancerClass.REGULAR:
            return "Regular"
        if self == BalancerClass.TU:
            return "TU"
        if self == BalancerClass.UNIVERSAL:
            return "Universal"
        raise RuntimeError(f"{self.value} is not stringified")


def make_NxM(num_inputs: int, num_outputs: int, balancer_class: BalancerClass = BalancerClass.REGULAR) -> BalancerNetwork:

    logger.info(f"Making {num_inputs}x{num_outputs} {balancer_class} balancer")

    if num_inputs == num_outputs:
        return make_NxN(num_inputs, balancer_class)

    if balancer_class == BalancerClass.UNIVERSAL:

        # make AxA universal, where A is the larger of the two IO counts
        max_io_count = max(num_inputs, num_outputs)
        ans = make_NxN(max_io_count, BalancerClass.UNIVERSAL)

        # trim I/Os to desired count
        for belt in ans.get_inputs()[num_inputs:] + ans.get_outputs()[num_outputs:]:
            ans.belts.remove(belt)

        # manual call to postprocess, normally this is done in combine_endtoend or make_NxN but we just manually edited the network
        ans.postprocess_nodes()

    else:

        upstream_class = BalancerClass.REGULAR
        downstream_class = BalancerClass.REGULAR

        wider_class = BalancerClass.TU if balancer_class == BalancerClass.TU else BalancerClass.REGULAR

        if num_inputs > num_outputs > 1:
            upstream_class = wider_class
        
        if num_outputs > num_inputs > 1:
            downstream_class = wider_class

        upstream = make_NxN(num_inputs, upstream_class)
        downstream = make_NxN(num_outputs, downstream_class)

        ans = BalancerNetwork.combine_endtoend(upstream, downstream)

        ans.opt_loop_flow()

    assert ans.get_num_inputs() == num_inputs
    assert ans.get_num_outputs() == num_outputs

    return ans


def make_NxN(num_ios: int, balancer_class: BalancerClass = BalancerClass.REGULAR) -> BalancerNetwork:
    logger.info(f"Making {num_ios}x{num_ios} {balancer_class} balancer")

    if num_ios == 0:
        ans = BalancerNetwork()
    elif num_ios == 1:
        ans = make1x1()
    elif num_ios == 2:
        ans = make_2x2()
    elif num_ios % 2 == 0:
        ans = make_NxN(num_ios // 2)
        ans = BalancerNetwork.combine_sidebyside(ans)
        if balancer_class == BalancerClass.TU and num_ios > 2:
            ans = BalancerNetwork.combine_endtoend(ans)
    else:
        ans = make_NxN(num_ios + 1, balancer_class)
        ans.loopback_ios(1)

    if balancer_class == BalancerClass.UNIVERSAL:
        logger.info("Making TU rebalancer")
        rebalancer = make_NxN(num_ios, BalancerClass.TU)
        ans = BalancerNetwork.make_tap_loop(ans, rebalancer)

    assert ans.get_num_inputs() == ans.get_num_outputs()
    assert ans.get_num_inputs() == num_ios

    return ans


def make1x1() -> BalancerNetwork:
    ans = BalancerNetwork()

    node_a = Node()
    node_o1 = Node()

    ans.belts.append(Belt(node_a, node_o1))

    ans.postprocess_nodes()
    return ans


def make_2x2() -> BalancerNetwork:

    ans = BalancerNetwork()

    node_a = Node()
    node_b = Node()
    node_1 = Node()
    node_o1 = Node()
    node_o2 = Node()

    ans.belts.append(Belt(node_a, node_1))
    ans.belts.append(Belt(node_b, node_1))
    ans.belts.append(Belt(node_1, node_o1))
    ans.belts.append(Belt(node_1, node_o2))

    ans.postprocess_nodes()
    return ans


def make_2x2_double() -> BalancerNetwork:
    return BalancerNetwork.combine_endtoend(make_2x2(), optimize=False)


def make_real_3x1() -> BalancerNetwork:

    ans = BalancerNetwork()

    input_nodes = [Node() for _ in range(4)]
    output_nodes = [Node() for _ in range(4)]
    int_nodes = [Node() for _ in range(18)]

    ans.belts.append(Belt(input_nodes[0], int_nodes[0], False, True))
    ans.belts.append(Belt(input_nodes[1], int_nodes[1], False, True))
    ans.belts.append(Belt(input_nodes[2], int_nodes[2], False, True))
    # ans.belts.append(Belt(input_nodes[3], int_nodes[3], False, True))
    ans.belts.append(Belt(int_nodes[0], int_nodes[4]))
    ans.belts.append(Belt(int_nodes[1], int_nodes[4]))
    ans.belts.append(Belt(int_nodes[2], int_nodes[5]))
    # ans.belts.append(Belt(int_nodes[3], int_nodes[5]))
    ans.belts.append(Belt(int_nodes[4], int_nodes[6]))
    ans.belts.append(Belt(int_nodes[4], int_nodes[7]))
    ans.belts.append(Belt(int_nodes[5], int_nodes[6]))
    ans.belts.append(Belt(int_nodes[5], int_nodes[7]))
    ans.belts.append(Belt(int_nodes[6], int_nodes[8]))
    ans.belts.append(Belt(int_nodes[6], int_nodes[12]))
    ans.belts.append(Belt(int_nodes[7], int_nodes[12]))
    ans.belts.append(Belt(int_nodes[7], int_nodes[13]))
    ans.belts.append(Belt(int_nodes[8], int_nodes[13]))
    # ans.belts.append(Belt(int_nodes[9], int_nodes[12]))
    # ans.belts.append(Belt(int_nodes[10], int_nodes[12]))
    # ans.belts.append(Belt(int_nodes[11], int_nodes[13]))
    ans.belts.append(Belt(int_nodes[12], int_nodes[14]))
    ans.belts.append(Belt(int_nodes[12], int_nodes[15]))
    ans.belts.append(Belt(int_nodes[13], int_nodes[14]))
    ans.belts.append(Belt(int_nodes[13], int_nodes[15]))
    ans.belts.append(Belt(int_nodes[14], int_nodes[16]))
    ans.belts.append(Belt(int_nodes[15], int_nodes[16]))
    ans.belts.append(Belt(int_nodes[14], int_nodes[17]))
    ans.belts.append(Belt(int_nodes[15], int_nodes[17]))
    ans.belts.append(Belt(int_nodes[16], int_nodes[5]))
    ans.belts.append(Belt(int_nodes[16], int_nodes[1]))
    ans.belts.append(Belt(int_nodes[17], int_nodes[0]))
    ans.belts.append(Belt(int_nodes[17], int_nodes[2]))
    ans.belts.append(Belt(int_nodes[8], output_nodes[0], True))
    # ans.belts.append(Belt(int_nodes[9], output_nodes[1], True))
    # ans.belts.append(Belt(int_nodes[10], output_nodes[2], True))
    # ans.belts.append(Belt(int_nodes[11], output_nodes[3], True))

    ans.postprocess_nodes()
    return ans


def make_real_3x1_reduced() -> BalancerNetwork:

    ans = BalancerNetwork()

    input_nodes = [Node() for _ in range(3)]
    output_node = Node()
    int_nodes = [Node() for _ in range(18)]

    ans.belts.append(Belt(input_nodes[0], int_nodes[0], False, True))
    ans.belts.append(Belt(input_nodes[1], int_nodes[1], False, True))
    ans.belts.append(Belt(input_nodes[2], int_nodes[2], False, True))

    ans.belts.append(Belt(int_nodes[0], int_nodes[3]))
    ans.belts.append(Belt(int_nodes[1], int_nodes[3]))
    ans.belts.append(Belt(int_nodes[2], int_nodes[4]))
    ans.belts.append(Belt(int_nodes[3], int_nodes[5]))
    ans.belts.append(Belt(int_nodes[4], int_nodes[5]))
    ans.belts.append(Belt(int_nodes[3], int_nodes[6]))
    ans.belts.append(Belt(int_nodes[4], int_nodes[6]))
    ans.belts.append(Belt(int_nodes[5], int_nodes[7]))
    ans.belts.append(Belt(int_nodes[6], int_nodes[7]))
    ans.belts.append(Belt(int_nodes[5], int_nodes[8]))
    ans.belts.append(Belt(int_nodes[8], int_nodes[4]))
    ans.belts.append(Belt(int_nodes[8], int_nodes[0]))
    ans.belts.append(Belt(int_nodes[7], int_nodes[1]))
    ans.belts.append(Belt(int_nodes[7], int_nodes[2]))

    ans.belts.append(Belt(int_nodes[6], output_node))

    ans.postprocess_nodes()
    return ans


def make_4x4_universal() -> BalancerNetwork:

    ans = BalancerNetwork()

    input_nodes = [Node() for _ in range(4)]
    output_nodes = [Node() for _ in range(4)]
    int_nodes = [Node() for _ in range(18)]

    ans.belts.append(Belt(input_nodes[0], int_nodes[0], False, True))
    ans.belts.append(Belt(input_nodes[1], int_nodes[1], False, True))
    ans.belts.append(Belt(input_nodes[2], int_nodes[2], False, True))
    ans.belts.append(Belt(input_nodes[3], int_nodes[3], False, True))
    ans.belts.append(Belt(int_nodes[0], int_nodes[4]))
    ans.belts.append(Belt(int_nodes[1], int_nodes[4]))
    ans.belts.append(Belt(int_nodes[2], int_nodes[5]))
    ans.belts.append(Belt(int_nodes[3], int_nodes[5]))
    ans.belts.append(Belt(int_nodes[4], int_nodes[6]))
    ans.belts.append(Belt(int_nodes[4], int_nodes[7]))
    ans.belts.append(Belt(int_nodes[5], int_nodes[6]))
    ans.belts.append(Belt(int_nodes[5], int_nodes[7]))
    ans.belts.append(Belt(int_nodes[6], int_nodes[8]))
    ans.belts.append(Belt(int_nodes[6], int_nodes[9]))
    ans.belts.append(Belt(int_nodes[7], int_nodes[10]))
    ans.belts.append(Belt(int_nodes[7], int_nodes[11]))
    ans.belts.append(Belt(int_nodes[8], int_nodes[13]))
    ans.belts.append(Belt(int_nodes[9], int_nodes[12]))
    ans.belts.append(Belt(int_nodes[10], int_nodes[12]))
    ans.belts.append(Belt(int_nodes[11], int_nodes[13]))
    ans.belts.append(Belt(int_nodes[12], int_nodes[14]))
    ans.belts.append(Belt(int_nodes[12], int_nodes[15]))
    ans.belts.append(Belt(int_nodes[13], int_nodes[14]))
    ans.belts.append(Belt(int_nodes[13], int_nodes[15]))
    ans.belts.append(Belt(int_nodes[14], int_nodes[16]))
    ans.belts.append(Belt(int_nodes[15], int_nodes[16]))
    ans.belts.append(Belt(int_nodes[14], int_nodes[17]))
    ans.belts.append(Belt(int_nodes[15], int_nodes[17]))
    ans.belts.append(Belt(int_nodes[16], int_nodes[3]))
    ans.belts.append(Belt(int_nodes[16], int_nodes[1]))
    ans.belts.append(Belt(int_nodes[17], int_nodes[0]))
    ans.belts.append(Belt(int_nodes[17], int_nodes[2]))
    ans.belts.append(Belt(int_nodes[8], output_nodes[0], True))
    ans.belts.append(Belt(int_nodes[9], output_nodes[1], True))
    ans.belts.append(Belt(int_nodes[10], output_nodes[2], True))
    ans.belts.append(Belt(int_nodes[11], output_nodes[3], True))

    ans.postprocess_nodes()
    return ans


def make_8x8_TU() -> BalancerNetwork:
    ans = BalancerNetwork()

    input_nodes = [Node() for _ in range(8)]
    output_nodes = [Node() for _ in range(8)]
    int_nodes = [Node() for _ in range(20)]

    ans.belts.append(Belt(input_nodes[0], int_nodes[0]))
    ans.belts.append(Belt(input_nodes[1], int_nodes[0]))
    ans.belts.append(Belt(input_nodes[2], int_nodes[1]))
    ans.belts.append(Belt(input_nodes[3], int_nodes[1]))
    ans.belts.append(Belt(input_nodes[4], int_nodes[2]))
    ans.belts.append(Belt(input_nodes[5], int_nodes[2]))
    ans.belts.append(Belt(input_nodes[6], int_nodes[3]))
    ans.belts.append(Belt(input_nodes[7], int_nodes[3]))

    ans.belts.append(Belt(int_nodes[0], int_nodes[4]))
    ans.belts.append(Belt(int_nodes[0], int_nodes[7]))
    ans.belts.append(Belt(int_nodes[1], int_nodes[4]))
    ans.belts.append(Belt(int_nodes[1], int_nodes[5]))
    ans.belts.append(Belt(int_nodes[2], int_nodes[5]))
    ans.belts.append(Belt(int_nodes[2], int_nodes[6]))
    ans.belts.append(Belt(int_nodes[3], int_nodes[6]))
    ans.belts.append(Belt(int_nodes[3], int_nodes[7]))
    ans.belts.append(Belt(int_nodes[4], int_nodes[12]))
    ans.belts.append(Belt(int_nodes[4], int_nodes[13]))
    ans.belts.append(Belt(int_nodes[5], int_nodes[8]))
    ans.belts.append(Belt(int_nodes[5], int_nodes[9]))
    ans.belts.append(Belt(int_nodes[6], int_nodes[12]))
    ans.belts.append(Belt(int_nodes[6], int_nodes[13]))
    ans.belts.append(Belt(int_nodes[7], int_nodes[8]))
    ans.belts.append(Belt(int_nodes[7], int_nodes[9]))
    ans.belts.append(Belt(int_nodes[8], int_nodes[10]))
    ans.belts.append(Belt(int_nodes[8], int_nodes[11]))
    ans.belts.append(Belt(int_nodes[9], int_nodes[10]))
    ans.belts.append(Belt(int_nodes[9], int_nodes[11]))
    ans.belts.append(Belt(int_nodes[10], int_nodes[17]))
    ans.belts.append(Belt(int_nodes[10], int_nodes[18]))
    ans.belts.append(Belt(int_nodes[11], int_nodes[16]))
    ans.belts.append(Belt(int_nodes[11], int_nodes[19]))
    ans.belts.append(Belt(int_nodes[12], int_nodes[14]))
    ans.belts.append(Belt(int_nodes[12], int_nodes[15]))
    ans.belts.append(Belt(int_nodes[13], int_nodes[14]))
    ans.belts.append(Belt(int_nodes[13], int_nodes[15]))
    ans.belts.append(Belt(int_nodes[14], int_nodes[16]))
    ans.belts.append(Belt(int_nodes[14], int_nodes[17]))
    ans.belts.append(Belt(int_nodes[15], int_nodes[18]))
    ans.belts.append(Belt(int_nodes[15], int_nodes[19]))

    ans.belts.append(Belt(int_nodes[16], output_nodes[0]))
    ans.belts.append(Belt(int_nodes[16], output_nodes[1]))
    ans.belts.append(Belt(int_nodes[17], output_nodes[2]))
    ans.belts.append(Belt(int_nodes[17], output_nodes[3]))
    ans.belts.append(Belt(int_nodes[18], output_nodes[4]))
    ans.belts.append(Belt(int_nodes[18], output_nodes[5]))
    ans.belts.append(Belt(int_nodes[19], output_nodes[6]))
    ans.belts.append(Belt(int_nodes[19], output_nodes[7]))

    ans.postprocess_nodes()
    return ans
