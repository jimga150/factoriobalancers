from factoriobalancers import common
from factoriobalancers.BalancerNetwork import BalancerNetwork
from factoriobalancers.Belt import Belt
from factoriobalancers.Node import Node

logger = common.setup_logger(__name__)


def make_NxM(num_inputs: int, num_outputs: int, tu: bool = False, universal: bool = False) -> BalancerNetwork:

    logger.info(f"Making {num_inputs}x{num_outputs} {'TU ' if tu else ''}balancer")

    if num_inputs == num_outputs:
        return make_NxN(num_inputs, tu, universal)

    if num_inputs == 1 or num_outputs == 1:
        upstream_tu = False
        downstream_tu = False
    elif num_inputs > num_outputs:
        upstream_tu = tu
        downstream_tu = False
    else:
        upstream_tu = False
        downstream_tu = tu

    upstream = make_NxN(num_inputs, upstream_tu)
    downstream = make_NxN(num_outputs, downstream_tu)

    ans = BalancerNetwork.combine_endtoend(upstream, downstream)

    if universal:
        logger.info("Making rebalancer")
        rebalancer = make_NxM(num_outputs, num_inputs, False, False)
        ans = BalancerNetwork.make_tap_loop(ans, rebalancer)

    ans.opt_loop_flow()

    assert ans.get_num_inputs() == num_inputs
    assert ans.get_num_outputs() == num_outputs

    return ans


def make_NxN(num_ios: int, tu: bool = False, universal: bool = False) -> BalancerNetwork:
    logger.info(f"Making {num_ios}x{num_ios} {'TU ' if tu else ''}balancer")

    if num_ios == 0:
        ans = BalancerNetwork()
    elif num_ios == 1:
        ans = make1x1()
    elif num_ios == 2:
        ans = make_2x2()
    elif num_ios % 2 == 0:
        ans = make_NxN(num_ios // 2)
        ans = BalancerNetwork.combine_sidebyside(ans)
        if tu and num_ios > 2:
            ans = BalancerNetwork.combine_endtoend(ans)
    else:
        ans = make_NxN(num_ios + 1, tu)
        ans.loopback_ios(1)

    if universal:
        if tu:
            logger.info("Making rebalancer")
            rebalancer = make_NxN(num_ios, False, False)
        else:
            logger.info("Copying as rebalancer")
            rebalancer = ans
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
