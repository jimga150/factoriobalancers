import sys

from factoriobalancers import BalancerNetwork_Book
from factoriobalancers import BalancerProofs
from factoriobalancers import common
from factoriobalancers import BalancerBlueprint
from factoriobalancers.BalancerNetwork import BalancerNetwork
from factoriobalancers.Belt import ColorStrategy

logger = common.setup_logger(__name__)

# TODO: go through lint log
# TODO: move blueprint book to text files
# TODO: make balancer blueprints
#   TODO: add balancer book balancers to use as cache, and to improve results
#       TODO: need NxNs marked with NxM_<level>, where <level> is normal, fast, express, or turbo
#               Store these as txt files with the BP string
#       TODO: make utility to convert these to rendered blueprints
#       TODO: group this with the interchange maker under a utilities file 
#   TODO: generate TU balancers
#   TODO: generate universal NxM balancers by applying universal method to NxM balancers
# TODO: make redistributors (just TU, no balance necessary)
# TODO: generate balancer networks
#   TODO: generate TU balancers
#   TODO: generate universal NxM balancers by applying universal method to NxM balancers
# TODO: add blueprint -> network conversion (network parsing)
#   TODO: handle belt weaving
#   TODO: handle lane interactions
# TODO: make actual UI
#   TODO: make buttons to start proofs
# TODO: make it more obvious why a blank image is blank (FactorioNotFoundException)


def main():

    # bp_str = "0eJyllNtum0AQhl9lNVettCDW8ZFnyFXlXjWRtcDErLSeRbuzjqnld68MdWo3RCnu5QD/N/xzOkJhIzbeEEN+hApD6U3DxhHk8KgJRaGtphJ9ENoGdwlF4bgWwVQYhHsRqMtaFGg5faInWtfexW3dRE4iWbMzjJX4sv7+9Qb2qtsgGu/2pkLxEq0V/KZLhfiG22i1v5Z4FI5sK7ZRe02MWAl2HyHEa40ktLXCUBM5COe7yEXuwjMtsrHmJ1YpSDClowD5jyMEsyVtz+XgtkHIYW88R21BAund+UH/RaLgJMFQhQfI1UneqZyMUj5eKR9GKddXyunpWQISGzbYm+6CdkNxV6CHXL2p8dB4DCFhryk0znNy7jNIaFww/aAc4QB5kqUzCS3kySSdnSRUxmPZv+8c/pVgMjrBDX+A+PCOGBprmNEPsHqSGiZN35EiVei33kWqPrWfdfZ/N6OfNhhIMrsjydgc89FFVrcZrpo4H+Av/qdQNx66HR2ysLzbQjbc3NXdg/dPJVHZiDFUHfeDKVTjd/Dyp92GPEswjDvIr068BKsLtJCD2qgNx43VhJvLiQUJe/Sh39mlmi5Wk8VyuZyv1OTP6chOvwAJ5hl/"
    bp_str = "0eJyllt2O2jAQhV/FmqtWCqgJ+cOPUdGraoUMmYIl40T2mCVFefcKomzTTdZdzKUTz3fG4zkaX2GnHDZGagJ+hQrt3siGZK2Bw+Zoanc4No4WTit5koQV+7L58ZXthBJ6j8YyoV5Fa1lj6rOskP1ySjF6i1sy9h0PTgkzDjHIaq1adnDCCE2IFaP6IwR7PaJmQikmdePIstrcV7Wj+/JGcySV/I3VEiKQ+1pb4D+vYOVBC3U7FrUNAoezNOSEggi0ON0+9DsWMXQRSF3hBXjcRQ9EFqPI5KHIzShy1b1EgJokSexTvy/arXanHRrg8Vs0XhqD1i7ICG2b2tBih4oggqa2sr+2K1yAL/JsvcwiaIGvlll3S+0dMwlhln7mKoRZ+JlpCDP3M7MQZuZn5iHM1M8sQpgrP7N8ppfSeeb6GWY2z4y/PdOgH0GnTrKNkkRo5nG+U8dTC3lhQ6PnXQSVNLjvf+dz6KmTvOjcm+fUQl6Yv4JT73hhqTezINMMjVMss38rmc5JBHlokMg/yHtqIn8bDRl/4uaDvJSP8v2vRDJ11ieaq6/2fQZvGyNrI6kFDkYejgRzKkFDK/MXPgmaWsNtlu+rk8xJBA2x8iGJoJlWPCQRNOLykcQcNMiu2Rj6EoEkPAEfvTsjUGKHCjjE22JLbjs8FSGCMxrbH7KM02KdFGVZ5us4+ft4Kro/RvqW3w=="
    print(BalancerBlueprint.BalancerBlueprint.decode_blueprint_str(bp_str))
    sys.exit(0)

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
    balancer88 = BalancerNetwork.combine_sidebyside(balancer44)
    balancer88TU = BalancerNetwork.combine_endtoend(balancer88)
    balancer88Uni = BalancerNetwork.make_tap_loop(balancer88, balancer88TU)
    balancer = balancer44TU

    # balancer44TU = BalancerNetwork_Book.make4x4TU()
    # balancer44 = BalancerNetwork_Book.make4x4()
    # balancer = Balancer.make_tap_loop(balancer44)

    '''
    I->O TU | reb TU    | Pass
       N    |   N       |   N
       N    |   Y       |   Y
       Y    |   N       |   Y
       Y    |   Y       |   Y
    '''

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


if __name__ == '__main__':
    main()
