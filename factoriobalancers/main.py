# import os
# import sys

from factoriobalancers import BalancerNetwork_Book
from factoriobalancers import BalancerProofs
from factoriobalancers import common
# from factoriobalancers import BalancerBlueprint
from factoriobalancers.BalancerNetwork import BalancerNetwork
from factoriobalancers.Belt import ColorStrategy

logger = common.setup_logger(__name__)

# TODO: convert this to a README, remove main
# TODO: make balancer blueprints
#   TODO: use generalized top/bottom left/right BP combiners
#   TODO: generate universal NxM balancers by applying universal method to NxM balancers
#       TODO: make tap extractor
#           TODO: clean up taps
#           TODO: BalancerBlueprint.make_tap_loop
# TODO: make loopback algorithm check for ability to use undergrounds to path through without adding height
# TODO: make redistributors (just TU, no balance necessary)
# TODO: generate balancer networks
#   TODO: generalize IO saturation expressions and common TU/partial TU stuff
# TODO: add blueprint -> network conversion (network parsing)
#   TODO: handle belt weaving
#   TODO: handle lane interactions
# TODO: make actual UI
#   TODO: make buttons to start proofs
# TODO: make it more obvious why a blank image is blank (FactorioNotFoundException)
# TODO: cache NxM balancers?


def main():

    # bp_str = Blueprint().to_bp_str()
    # print(bp_str)
    # print(Blueprint.decode_blueprint_str(bp_str))

    # common.clear_output_folder()
    # for n in range(2, 20, 2):
    #     for ul in [4, 6, 8, 10]:
    #         bp = Blueprint.from_bp_str(sat.blueprint_encode(sat.interchange_aw(n, ul)[0])[0])
    #         BluePrintRenderer.render(bp, f"{n}_{ul}")
    #
    # sys.exit(0)

    # p1, p2, p3 = z3.Bools('p1 p2 p3')
    # x, y = z3.Ints('x y')
    # s = z3.Solver()
    # s.add(z3.Implies(p1, x > 0))
    # s.add(z3.Implies(p2, y > x))
    # s.add(z3.Implies(p2, y < 1))
    # s.add(z3.Implies(p3, y > -3))
    # s.check(p1, p2, p3)
    # core = s.unsat_core()
    #
    # print(f"Unsat core:")
    # for a in core:
    #     print(a)

    # balancer3x3TU = Balancer.combine_endtoend(BalancerNetwork_Book.make3x3(), BalancerNetwork_Book.make3x3())
    # balancer = BalancerNetwork_Book.combine_endtoend(balancer3x3TU, BalancerNetwork_Book.make_3x1())
    # balancer = BalancerNetwork_Book.make_2x1_pri_in()
    # balancer = BalancerNetwork_Book.make_3x1()
    # balancer = BalancerNetwork_Book.make_3x1_bigloop()
    # balancer = BalancerNetwork_Book.make_4x4_universal()
    # balancer = BalancerNetwork_Book.make_4x4_universal_blocked()
    # balancer = BalancerNetwork_Book.make4x4()
    # balancer = BalancerNetwork_Book.make4x4TU()
    # balancer = BalancerNetwork_Book.make_real_3x1_reduced()
    # balancer = BalancerNetwork_Book.make2x4_tl()
    # balancer = BalancerNetwork_Book.make_4x3()
    # balancer = BalancerNetwork_Book.make3x3()
    # balancer = BalancerNetwork_Book.make_2x2()

    # hopefully this makes a TU 8x8
    balancer44 = BalancerNetwork_Book.make_NxN(4)
    balancer44TU = BalancerNetwork.combine_endtoend(balancer44)
    # balancer88 = BalancerNetwork.combine_sidebyside(balancer44)
    # balancer88TU = BalancerNetwork.combine_endtoend(balancer88)
    # balancer88Uni = BalancerNetwork.make_tap_loop(balancer88, balancer88TU)
    balancer = balancer44TU

    # balancer44TU = BalancerNetwork_Book.make4x4TU()
    # balancer44 = BalancerNetwork_Book.make4x4()
    # balancer = Balancer.make_tap_loop(balancer44)

    """
    I->O TU | reb TU    | Pass
       N    |   N       |   N
       N    |   Y       |   Y
       Y    |   N       |   Y
       Y    |   Y       |   Y
    """

    # universal balancers cannot simply be combined to make larger universal balancers
    # you have to make a rebalancer at the net I/O layer

    # two partial TU balancers can be combined to make a full TU balancer
    # A TU balancer rebalancing a non-TU balancer (or vice versa) makes a universal balancer

    # if BalancerNetwork_Book.test_balance(balancer, exit_on_fail=False, test_input_blocking=True, test_output_blocking=True, max_threads=3):
    #     print("Pass")
    # else:
    #     print("Fail")
    #
    # balancer.calc_balance()
    # balancer.render()
    # balancer.export_to_sat_network()

    if BalancerProofs.total_balance_proof(balancer):
        logger.info("Pass")
    else:
        logger.info("Fail")

    balancer.render("pri", color_strat=ColorStrategy.PRIORITY)
    balancer.render("flow", color_strat=ColorStrategy.FLOW)
    balancer.render("bp", color_strat=ColorStrategy.BACKPRESSURE)


if __name__ == "__main__":
    main()
