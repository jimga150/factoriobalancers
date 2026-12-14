import copy
import time
import unittest
from multiprocessing.dummy import Pool
from pathlib import Path

import z3

import BalancerBlueprint_Book
import BalancerNetwork_Book
import BalancerProofs
import BluePrintRenderer
import Blueprint_Book
import UniqueIDObj
import common
import factorio_sat_callable as sat
from BPEntity import BLExpress
from BalancerBlueprint import BalancerBlueprint
from BalancerNetwork import BalancerNetwork
from Belt import ColorStrategy
from Node import Node

logger = common.setup_logger(__name__)


class NodeTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        num_nodes = 1000
        cls.nodes = []
        for i in range(num_nodes):
            cls.nodes.append(Node())

    def test_node_collision(self):
        self.check_collisions(self.nodes)

    def test_node_copying(self):
        new_nodes = copy.deepcopy(self.nodes)
        new_nodes.extend(copy.deepcopy(self.nodes))
        self.check_collisions(new_nodes)

    def test_node_attr_copying(self):
        new_nodes = copy.deepcopy(self.nodes)
        i = 0
        prefix = "node_"
        for node in new_nodes:
            node.name = f"{prefix}{i}"
        new_nodes2 = copy.deepcopy(new_nodes)

        for node in new_nodes2:
            self.assertEqual(prefix in str(node), True)

    def test_node_threadsafe(self):

        UniqueIDObj.copy_delay = 0.01

        result_nodes = []
        with Pool() as pool:
            results = pool.imap_unordered(copy.deepcopy, self.nodes, chunksize=10)
            for result in results:
                result_nodes.append(result)

        self.check_collisions(result_nodes)

    def check_collisions(self, nodes: list[Node]):
        for node in nodes:
            same_names = [x for x in nodes if str(x) == str(node)]
            if len(same_names) > 1:
                logger.error(f"Error: {node} has a duplicate in the node list. Nodes:")
                for node in nodes:
                    logger.error(f"{str(node)} ({hash(node)}) ({id(node)})")
                logger.error("same_names:")
                for node in same_names:
                    logger.error(f"{str(node)} ({hash(node)}) ({id(node)})")
                self.assertEqual(1, len(same_names))

class BalancerNetworkTests(unittest.TestCase):
    def runtest_balancer(self, balancer: BalancerNetwork, ptu: bool, tu: bool, pi: bool, fi: bool, po: bool, fo: bool, name: str = ""):

        if len(name) > 0:
            name += " "

        with self.subTest(msg=f"{name}Partially TU"):
            self.assertEqual(ptu, BalancerProofs.partially_tu_proof(balancer))

        with self.subTest(msg=f"{name}TU"):
            self.assertEqual(tu, BalancerProofs.tu_proof(balancer))

        with self.subTest(msg=f"{name}Partially Input Balanced"):
            self.assertEqual(pi, BalancerProofs.partially_input_balanced_proof(balancer))

        with self.subTest(msg=f"{name}Input balanced"):
            self.assertEqual(fi, BalancerProofs.input_balanced_proof(balancer))

        with self.subTest(msg=f"{name}Partially Output Balanced"):
            self.assertEqual(po, BalancerProofs.partially_output_balanced_proof(balancer))

        with self.subTest(msg=f"{name}Output Balanced"):
            self.assertEqual(fo, BalancerProofs.output_balanced_proof(balancer))

class CustomBalancerNetworkTests(BalancerNetworkTests):

    @classmethod
    def setUpClass(cls):

        common.clear_output_folder()

        cls.balancer22d = BalancerNetwork_Book.make_2x2_double()
        cls.balancer31 = BalancerNetwork_Book.make_NxM(3, 1)
        cls.balancer44 = BalancerNetwork_Book.make_NxN(4)
        cls.balancer44TU = BalancerNetwork.combine_endtoend(cls.balancer44)
        cls.balancer44loop = BalancerNetwork.make_tap_loop(cls.balancer44TU, cls.balancer44)
        cls.balancer88TU = BalancerNetwork_Book.make_8x8_TU()

    def test_2x2d(self):

        # s = self.balancer22d.get_solver()
        # s.push()
        # s.assert_and_track(z3.Sum([x.supply_var() for x in self.balancer22d.get_outputs()]) == z3.Sum([x.demand_var() for x in self.balancer22d.get_outputs()]), "all_equal")

        self.runtest_balancer(self.balancer22d, True, True, True, True, True, True)

        # s.pop()

    def test_4x4(self):
        self.runtest_balancer(self.balancer44, True, False, True, False, True, False)

    def test_4x4TU(self):
        self.runtest_balancer(self.balancer44TU, True, True, True, False, True, False)

    def test_4x4Universal(self):
        self.runtest_balancer(self.balancer44loop, True, True, True, True, True, True)

    def test_8x8TU(self):
        self.runtest_balancer(self.balancer88TU, True, True, True, False, True, False)

    def test_network_equivalency(self):
        for balancer in [self.balancer22d, self.balancer31, self.balancer44]:
            other_balancer = copy.deepcopy(balancer)
            self.assertEqual(True, balancer.equivalent_to(other_balancer))

    def test_network_nonequivalency(self):
        other_balancer = self.balancer44TU
        for balancer in [self.balancer22d, self.balancer31, self.balancer44]:
            self.assertEqual(False, balancer.equivalent_to(other_balancer))

    def test_bp_network(self):

        bp_net_pairs = [
            ("3-1 TU", self.balancer31),
            ("4x4 TU", self.balancer44TU),
        ]

        for bp_name, balancer_net_ref in bp_net_pairs:
            with self.subTest(msg=bp_name):
                bp = BalancerBlueprint.from_bp_str(Blueprint_Book.blueprint_strs[bp_name])
                bp_net, net_map = bp.get_network()

                if common.debug:
                    bp_net.render(bp_name + "_derived")
                    balancer_net_ref.render(bp_name + "_ref")
                    BluePrintRenderer.renderToFile(bp, bp_name + "_bp")

                self.assertEqual(True, bp_net.equivalent_to(balancer_net_ref))

class BookBalancerNetworkTests(BalancerNetworkTests):

    def test_NxN(self):
        max_n = 8
        for n in range(1, max_n+1):
            balancer = BalancerNetwork_Book.make_NxN(n)
            self.runtest_balancer(balancer, True, n <= 2, True, n <= 2, True, n <= 2, f"{n}x{n}")

    def test_NxM(self):
        max_in = 6
        max_out = 6
        for num_inputs in range(1, max_in + 1):
            for num_outputs in range(1, max_out+1):
                self.make_runtest_NxM_balancer(num_inputs, num_outputs)

    def test_play(self):
        self.make_runtest_NxM_balancer(1, 5)

    def make_runtest_NxM_balancer(self, num_inputs: int, num_outputs: int):
        balancer = BalancerNetwork_Book.make_NxM(num_inputs, num_outputs)
        self.runtest_balancer(
            balancer,
            True,
            (num_inputs <= 2 and num_outputs <= 2) or num_inputs == 1 or num_outputs == 1,
            True,
            num_inputs <= 2,
            True,
            num_outputs <= 2,
            f"{num_inputs}x{num_outputs}"
        )

class SplitterTests(unittest.TestCase):
    # test various configurations of supply and demand against actual data in factorio

    # all external vars are of the form n/denominator
    denominator = common.ext_var_quant_denom if common.use_quant_ext_vars else 1

    @classmethod
    def setUpClass(cls):
        cls.balancer22 = BalancerNetwork_Book.make_2x2()
        cls.solver = cls.balancer22.get_solver()

    def setUp(self):
        if common.use_quant_ext_vars:
            self.assertGreaterEqual(common.ext_var_quant_denom, self.denominator)
        self.solver.push()

    def tearDown(self):
        self.solver.pop()

    def runtest_splitter(self, in_supplies: list[float], in_demands: list[float|str], out_supplies: list[float|str], out_demands: list[float]):

        self.assertEqual(2, len(in_supplies))
        self.assertEqual(2, len(in_demands))
        self.assertEqual(2, len(out_supplies))
        self.assertEqual(2, len(out_demands))

        if common.use_quant_ext_vars:
            in_supplies = [x*self.denominator for x in in_supplies]
            out_demands = [x*self.denominator for x in out_demands]

        for belt, supply in zip(self.balancer22.get_inputs(), in_supplies):
            self.solver.assert_and_track(belt.supply_var() == supply, f"{belt}_s_eq_{supply}")

        for belt, demand in zip(self.balancer22.get_outputs(), out_demands):
            self.solver.assert_and_track(belt.demand_var() == demand, f"{belt}_d_eq_{demand}")

        check_result = self.solver.check()

        if check_result == z3.unsat:
            logger.error("Unsat core:")
            logger.error(self.solver.unsat_core())

        self.assertEqual(z3.sat, check_result)

        self.balancer22.set_to_model()
        if common.debug:
            test_dbg_name = ""
            test_dbg_name += "[" + (", ".join(str(x) for x in in_supplies)) + "], "
            test_dbg_name += "[" + (", ".join(str(x) for x in in_demands)) + "], "
            test_dbg_name += "[" + (", ".join(str(x) for x in out_supplies)) + "], "
            test_dbg_name += "[" + (", ".join(str(x) for x in out_demands)) + "]"
            self.balancer22.render(test_dbg_name, ColorStrategy.BACKPRESSURE)

        for belt, demand in zip(self.balancer22.get_inputs(), in_demands):
            self.compareVals(float(belt.demand)/self.denominator, demand)

        for belt, supply in zip(self.balancer22.get_outputs(), out_supplies):
            self.compareVals(float(belt.supply)/self.denominator, supply)

    def compareVals(self, actual: float, expected: float|str):
        if expected == "X":
            return
        elif type(expected) is int or type(expected) is float:
            self.assertEqual(expected, actual)
        elif expected[:2] == '<=':
            self.assertLessEqual(actual, float(expected[2:]))
        elif expected[:1] == '<':
            self.assertLess(actual, float(expected[1:]))
        elif expected[:2] == '>=':
            self.assertGreaterEqual(actual, float(expected[2:]))
        elif expected[:1] == '>':
            self.assertGreater(actual, float(expected[1:]))
        else:
            self.assertTrue(False, msg="value check failed all type/formatting checks")

    # depreciated--with the way supply is currently handled (generating oversupply when reacting to demand),
    # splitters no longer are totally reversible the way this test checks them.
    # the flow is still reversible, but this test makes supply imperative
    def runtest_splitter_bothways(self, in_supplies: list[float], in_demands: list[float|str], out_supplies: list[float|str], out_demands: list[float]):
        # run a splitter test, both in the intended way, and reversing supply and demand parameters. should produce the same result both times

        # normal way
        self.runtest_splitter(in_supplies, in_demands, out_supplies, out_demands)

        # clear asserts from last test
        self.solver.pop()
        self.solver.push()

        # reverse
        self.runtest_splitter(out_demands, out_supplies, in_demands, in_supplies)

    def test_even_supply(self):
        # distributes supply evenly among higher demands
        self.runtest_splitter([0, 1], [">=0", ">=1"], [0.5, 0.5], [1, 1])

    def test_uneven_unsaturated_supply(self):
        # total supply is still less than total demand, but one supply gets higher to meet higher demand
        # while the other one caps out at its lower demand
        self.runtest_splitter([0.25, 1], [">=0.25", ">=1"], [">=0.5", 0.75], [0.5, 1])

    def test_uneven_saturated_supply(self):
        # total supply = total demand, but the numbers change so we can see its redistributing
        self.runtest_splitter([0.25, 1], [0.25, 1], [">=0.5", 0.75], [0.5, 0.75])

    def test_oversupply(self):
        # total supply > total demand, so both supplies just need to saturate demand
        self.runtest_splitter([0.75, 0.75], [0.375, 0.375], [">=0.5", ">=0.25"], [0.5, 0.25])

class BlueprintTests(unittest.TestCase):

    def test_import_export(self):
        for name, bp_str in Blueprint_Book.blueprint_strs.items():
            with self.subTest(msg=name):
                self.import_export_same(bp_str)

    def import_export_same(self, bp_str: str):
        # imports a blueprint string, export it, and test if the blueprint strings decode identically
        bp = BalancerBlueprint.from_bp_str(bp_str)
        export_str = bp.to_bp_str()

        logger.debug(export_str)

        bp_dict_1 = BalancerBlueprint.decode_blueprint_str(bp_str)
        bp_dict_2 = BalancerBlueprint.decode_blueprint_str(export_str)

        # check that each entity list has sequential entity numbers
        bp1_entity_numbers = [int(x["entity_number"]) for x in bp_dict_1["entities"]]
        bp1_entity_numbers.sort()
        for i, e_num in enumerate(bp1_entity_numbers):
            self.assertEqual(e_num, i+1)

        bp2_entity_numbers = [int(x["entity_number"]) for x in bp_dict_2["entities"]]
        bp2_entity_numbers.sort()
        for i, e_num in enumerate(bp2_entity_numbers):
            self.assertEqual(e_num, i+1)

        # nuke entity numbers to remove them from the comparison
        for entity_dict in bp_dict_1["entities"]:
            entity_dict["entity_number"] = None

        for entity_dict in bp_dict_2["entities"]:
            entity_dict["entity_number"] = None

        self.assertEqual(True, common.dicts_eq(bp_dict_1, bp_dict_2))

    def test_network_sat_network(self):
        # BalancerNetwork -> SAT network -> blueprint string -> BalancerBlueprint -> BalancerNetwork
        # test equivalency
        for n in range(2, 5+1):
            with self.subTest(n=n):
                bn = BalancerNetwork_Book.make_NxN(n)
                sat_net_str = bn.export_to_sat_network()
                logger.debug(sat_net_str)
                if common.debug:
                    sat.network_render(sat_net_str, f"{n}_sat_net.png")
                sat_bp = sat.belt_balancer(sat_net_str, 6 + 2*n, int(float(n)/2 + 1)*2, underground_length=BLExpress.underground_length)[0]
                bp_str = sat.blueprint_encode(sat_bp, level=BLExpress.name)[0]
                bp = BalancerBlueprint.from_bp_str(bp_str)
                BluePrintRenderer.renderToFile(bp, f"{n}_bp.png")
                bn2, _ = bp.get_network()
                self.assertEqual(True, bn.equivalent_to(bn2))

    def test_balancer_gen_scratch(self):
        n = 5
        m = 1
        bp = BalancerBlueprint.from_network(BalancerNetwork_Book.make_NxM(n, m), BLExpress)
        BluePrintRenderer.renderToFile(bp, f"{n}x{m}t_bp.png")
        bp2 = BalancerBlueprint_Book.make_NxM(n, m)
        BluePrintRenderer.renderToFile(bp2, f"{n}x{m}t2_bp.png")
        logger.info(f"Done")

    def test_balancer_gen_nxn(self):
        for n in range(1, 10+1):
            with self.subTest(n=n):
                logger.info(f"Generating {n}x{n}...")
                bp = BalancerBlueprint_Book.make_NxN(n)
                BluePrintRenderer.renderToFile(bp, f"{n}_bp.png")

    def test_balancer_gen_nxm(self):
        common.clear_output_folder()
        balancer_times = {}
        max_io_count = 8
        for n in range(1, max_io_count+1):
            for m in range(1, max_io_count+1):
                start = time.time()
                # with self.subTest(n=n, m=m):
                logger.info(f"Generating {n}x{m}...")
                bp = BalancerBlueprint_Book.make_NxM(n, m)
                BluePrintRenderer.renderToFile(bp, f"{n}x{m}_bp.png")
                bp_filename = Path(common.output_folder) / f"{n}x{m}_bp.txt"
                with open(bp_filename, "w", encoding="utf-8") as file:
                    file.write(bp.to_bp_str())
                end = time.time()
                elapsed = end - start
                balancer_times[f"{n}x{m}"] = elapsed
                logger.info(f"Generated {n}x{m} in {elapsed} seconds.")

        logger.info(f"Done. Generation times:")
        for k, v in balancer_times.items():
            logger.info(f"{k}: {v} s")

class BlueprintRendererTests(unittest.TestCase):
    def test_render(self):
        bp_strs_path = Path("output_saved_renderbad")
        for file_path in bp_strs_path.glob("*.txt"):
            filename = file_path.name
            logger.info(f"Rendering {filename}...")

            bp_str = None
            with open(file_path, "r", encoding="utf-8") as file:
                bp_str = file.read()

            bp = BalancerBlueprint.from_bp_str(bp_str)
            BluePrintRenderer.renderToFile(bp, f"{filename}.png")

if __name__ == '__main__':
    unittest.main()
