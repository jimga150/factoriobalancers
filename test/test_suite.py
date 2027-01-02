import copy
import datetime
import time
import unittest
from multiprocessing.dummy import Pool
from pathlib import Path

import z3

from factorio_sat import blueprint, interchange
from factoriobalancers import BalancerBlueprint_Book
from factoriobalancers import BalancerNetwork_Book
from factoriobalancers import BalancerProofs
from factoriobalancers import BluePrintRenderer
from factoriobalancers import UniqueIDObj
from factoriobalancers import common
from factoriobalancers import BPEntity
from factoriobalancers.BalancerBlueprint import BalancerBlueprint
from factoriobalancers.BalancerNetwork import BalancerNetwork
from factoriobalancers.Belt import ColorStrategy
from factoriobalancers.Node import Node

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
    def runtest_balancer(
        self,
        balancer: BalancerNetwork,
        ptu: bool,
        tu: bool,
        pi: bool,
        fi: bool,
        po: bool,
        fo: bool,
        name: str = "",
    ):

        if len(name) > 0:
            name += ": "

        with self.subTest(msg=f"{name}Partially TU"):
            self.assertEqual(ptu, BalancerProofs.partially_tu_proof(balancer))

        with self.subTest(msg=f"{name}TU"):
            self.assertEqual(tu, BalancerProofs.tu_proof(balancer))

        with self.subTest(msg=f"{name}Partially Input Balanced"):
            self.assertEqual(
                pi, BalancerProofs.partially_input_balanced_proof(balancer)
            )

        with self.subTest(msg=f"{name}Input balanced"):
            self.assertEqual(fi, BalancerProofs.input_balanced_proof(balancer))

        with self.subTest(msg=f"{name}Partially Output Balanced"):
            self.assertEqual(
                po, BalancerProofs.partially_output_balanced_proof(balancer)
            )

        with self.subTest(msg=f"{name}Output Balanced"):
            self.assertEqual(fo, BalancerProofs.output_balanced_proof(balancer))


class CustomBalancerNetworkTests(BalancerNetworkTests):

    @classmethod
    def setUpClass(cls):
        cls.balancer22d = BalancerNetwork_Book.make_2x2_double()
        cls.balancer31 = BalancerNetwork_Book.make_NxM(3, 1)
        cls.balancer44 = BalancerNetwork_Book.make_NxN(4)
        cls.balancer44TU = BalancerNetwork.combine_endtoend(cls.balancer44)
        cls.balancer44loop = BalancerNetwork.make_tap_loop(
            cls.balancer44TU, cls.balancer44
        )
        cls.balancer88TU = BalancerNetwork_Book.make_8x8_TU()

    def test_2x2d(self):

        # s = self.balancer22d.get_solver()
        # s.push()
        # s.assert_and_track(z3.Sum([x.supply_var() for x in self.balancer22d.get_outputs()])
        # == z3.Sum([x.demand_var() for x in self.balancer22d.get_outputs()]), "all_equal")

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
            ("3_1_TU", self.balancer31),
            ("4x4_TU", self.balancer44TU),
        ]

        blueprint_strs = BalancerBlueprint_Book.get_blueprint_strs_from(
            BalancerBlueprint_Book.test_bp_folder
        )

        for bp_name, balancer_net_ref in bp_net_pairs:
            with self.subTest(msg=bp_name):
                bp = BalancerBlueprint.from_bp_str(blueprint_strs[bp_name])
                BluePrintRenderer.renderBpToFile(bp, bp_name + "_bp")
                bp_net, _ = bp.get_network()

                if common.debug:
                    bp_net.render(bp_name + "_derived")
                    balancer_net_ref.render(bp_name + "_ref")
                    BluePrintRenderer.renderBpToFile(bp, bp_name + "_bp")

                self.assertEqual(True, bp_net.equivalent_to(balancer_net_ref))


class BookBalancerNetworkTests(BalancerNetworkTests):

    def test_NxN(self):
        max_n = 8
        for bc in BalancerNetwork_Book.BalancerClass:
            for n in range(1, max_n + 1):
                self.make_runtest_NxM_balancer(n, n, bc)

    def test_NxM(self):
        max_in = 6
        max_out = 6
        for bc in BalancerNetwork_Book.BalancerClass:
            for num_inputs in range(1, max_in + 1):
                for num_outputs in range(1, max_out + 1):
                    self.make_runtest_NxM_balancer(num_inputs, num_outputs, bc)

    def test_play(self):
        self.make_runtest_NxM_balancer(
            1, 6, BalancerNetwork_Book.BalancerClass.UNIVERSAL
        )

    def make_runtest_NxM_balancer(
        self,
        num_inputs: int,
        num_outputs: int,
        balancer_class: BalancerNetwork_Book.BalancerClass = BalancerNetwork_Book.BalancerClass.REGULAR,
    ):
        balancer = BalancerNetwork_Book.make_NxM(
            num_inputs, num_outputs, balancer_class
        )
        self.runtest_balancer(
            balancer,
            True,
            (num_inputs <= 2 and num_outputs <= 2)
            or num_inputs == 1
            or num_outputs == 1
            or balancer_class.value >= BalancerNetwork_Book.BalancerClass.TU.value,
            True,
            num_inputs <= 2
            or balancer_class == BalancerNetwork_Book.BalancerClass.UNIVERSAL,
            True,
            num_outputs <= 2
            or balancer_class == BalancerNetwork_Book.BalancerClass.UNIVERSAL,
            f"{num_inputs}x{num_outputs} {balancer_class}",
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

    def runtest_splitter(
        self,
        in_supplies: list[float],
        in_flows: list[float | str],
        out_flows: list[float | str],
        out_demands: list[float],
    ):

        self.assertEqual(2, len(in_supplies))
        self.assertEqual(2, len(in_flows))
        self.assertEqual(2, len(out_flows))
        self.assertEqual(2, len(out_demands))

        if common.use_quant_ext_vars:
            in_supplies = [x * self.denominator for x in in_supplies]
            out_demands = [x * self.denominator for x in out_demands]

        for belt, supply in zip(self.balancer22.get_inputs(), in_supplies):
            self.solver.assert_and_track(
                belt.supply_var() == supply, f"{belt}_s_eq_{supply}"
            )

        for belt, demand in zip(self.balancer22.get_outputs(), out_demands):
            self.solver.assert_and_track(
                belt.demand_var() == demand, f"{belt}_d_eq_{demand}"
            )

        check_result = self.solver.check()

        if check_result == z3.unsat:
            logger.error("Unsat core:")
            logger.error(self.solver.unsat_core())

        self.assertEqual(z3.sat, check_result)

        self.balancer22.set_to_model()
        if common.debug:
            test_dbg_name = ""
            test_dbg_name += "[" + (", ".join(str(x) for x in in_supplies)) + "], "
            test_dbg_name += "[" + (", ".join(str(x) for x in in_flows)) + "], "
            test_dbg_name += "[" + (", ".join(str(x) for x in out_flows)) + "], "
            test_dbg_name += "[" + (", ".join(str(x) for x in out_demands)) + "]"
            self.balancer22.render(test_dbg_name, ColorStrategy.BACKPRESSURE)

        for belt, demand in zip(self.balancer22.get_inputs(), in_flows):
            self.compareVals(float(belt.flow) / self.denominator, demand)

        for belt, supply in zip(self.balancer22.get_outputs(), out_flows):
            self.compareVals(float(belt.flow) / self.denominator, supply)

    def compareVals(self, actual: float, expected: float | str):
        if expected == "X":
            return
        elif type(expected) is int or type(expected) is float:
            self.assertEqual(expected, actual)
        elif expected[:2] == "<=":
            self.assertLessEqual(actual, float(expected[2:]))
        elif expected[:1] == "<":
            self.assertLess(actual, float(expected[1:]))
        elif expected[:2] == ">=":
            self.assertGreaterEqual(actual, float(expected[2:]))
        elif expected[:1] == ">":
            self.assertGreater(actual, float(expected[1:]))
        else:
            self.assertTrue(False, msg="value check failed all type/formatting checks")

    # depreciated--with the way supply is currently handled (generating oversupply when reacting to demand),
    # splitters no longer are totally reversible the way this test checks them.
    # the flow is still reversible, but this test makes supply imperative
    def runtest_splitter_bothways(
        self,
        in_supplies: list[float],
        in_demands: list[float | str],
        out_supplies: list[float | str],
        out_demands: list[float],
    ):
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
        self.runtest_splitter(
            [0.75, 0.75], [0.375, 0.375], [">=0.5", ">=0.25"], [0.5, 0.25]
        )


class BlueprintTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.blueprint_strs = BalancerBlueprint_Book.get_blueprint_strs_from(
            BalancerBlueprint_Book.test_bp_folder
        )

    def test_import_export(self):
        for name, bp_str in self.blueprint_strs.items():
            with self.subTest(msg=name):
                self.import_export_same(bp_str)

    def import_export_same(self, bp_str: str):
        # imports a blueprint string, export it, and test if the blueprint strings decode identically
        bp = BalancerBlueprint.from_bp_str(bp_str)
        export_str = bp.to_bp_str()

        logger.debug(export_str)

        bp2 = BalancerBlueprint.from_bp_str(export_str)

        self.check_bps_eq(bp, bp2)

    def check_bps_eq(self, bp1: BalancerBlueprint, bp2: BalancerBlueprint):
        bp_dict_1 = bp1.to_bp_dict()["blueprint"]
        bp_dict_2 = bp2.to_bp_dict()["blueprint"]

        # check that each entity list has sequential entity numbers
        bp1_entity_numbers = [int(x["entity_number"]) for x in bp_dict_1["entities"]]
        bp1_entity_numbers.sort()
        for i, e_num in enumerate(bp1_entity_numbers):
            self.assertEqual(e_num, i + 1)

        bp2_entity_numbers = [int(x["entity_number"]) for x in bp_dict_2["entities"]]
        bp2_entity_numbers.sort()
        for i, e_num in enumerate(bp2_entity_numbers):
            self.assertEqual(e_num, i + 1)

        # nuke entity numbers to remove them from the comparison
        for entity_dict in bp_dict_1["entities"]:
            entity_dict["entity_number"] = None

        for entity_dict in bp_dict_2["entities"]:
            entity_dict["entity_number"] = None

        bp_dict_1["entities"] = sorted(
            bp_dict_1["entities"],
            key=lambda d: (d["position"]["y"], d["position"]["x"]),
        )
        bp_dict_2["entities"] = sorted(
            bp_dict_2["entities"],
            key=lambda d: (d["position"]["y"], d["position"]["x"]),
        )

        self.assertEqual(True, common.dicts_eq(bp_dict_1, bp_dict_2))

    def test_network_sat_network(self):
        # BalancerNetwork -> SAT network -> blueprint string -> BalancerBlueprint -> BalancerNetwork
        # test equivalency
        for n in range(2, 4 + 1):
            with self.subTest(n=n):
                bn = BalancerNetwork_Book.make_NxN(n)
                bp = BalancerBlueprint.from_balancer_network(bn, BPEntity.BLExpress)
                BluePrintRenderer.renderBpToFile(bp, f"{n}_bp")
                bn2, _ = bp.get_network()
                self.assertEqual(True, bn.equivalent_to(bn2))

    def test_transformations(self):

        # functions that can be put in an array to sequence transformation actions
        def cw(bp):
            bp.rotate(BPEntity.Rotation.CW)

        def ccw(bp):
            bp.rotate(BPEntity.Rotation.CCW)

        def h(bp):
            bp.flip(BPEntity.Axis.HORIZONTAL)

        def v(bp):
            bp.flip(BPEntity.Axis.VERTICAL)

        # all of these should simplify to the identity transformation
        subtests = [
            ("cw_360", [cw] * 4),  # rotate all the way around clockwise
            ("ccw_360", [ccw] * 4),  # rotate all the way around counterclockwise
            ("h2", [h] * 2),  # flip horizontally twice
            ("v2", [v] * 2),  # flip vertically twice
            ("hvhv", [h, v] * 2),  # flip horizontally, then vertically, then repeat
            ("vhvh", [v, h] * 2),  # flip vertically, then horizontally, then repeat
            (
                "hv180",
                [h, v, cw, cw],
            ),  # flip horizontally, then vertically, then rotate 180 degrees
        ]

        for name, bp_str in self.blueprint_strs.items():

            bp = BalancerBlueprint.from_bp_str(bp_str)
            if common.debug:
                BluePrintRenderer.renderBpToFile(bp, "test_transformations_bp")

            for subtest_name, actions in subtests:
                with self.subTest(name=subtest_name):
                    bp2 = copy.deepcopy(bp)
                    for action in actions:
                        action(bp2)
                    if common.debug:
                        BluePrintRenderer.renderBpToFile(
                            bp2, f"test_transformations_bp_{name}_{subtest_name}"
                        )
                    self.check_bps_eq(bp, bp2)

    def test_balancer_gen_scratch(self):
        n = 18
        m = 18
        # bp = BalancerBlueprint.from_network(BalancerNetwork_Book.make_NxM(n, m), BPEntity.BLExpress)
        # BluePrintRenderer.renderBpToFile(bp, f"{n}x{m}t_bp")
        bp2 = BalancerBlueprint_Book.make_NxM(n, m, tu=True)
        BluePrintRenderer.renderBpToFile(bp2, f"{n}x{m}t2_bp")
        logger.info("Done")

    def test_balancer_gen_nxn(self):
        max_io_count = 20
        for tu in (False, True):
            for n in range(1, max_io_count + 1):
                with self.subTest(n=n, tu=tu):
                    bp = BalancerBlueprint_Book.make_NxN(n, tu=tu)
                    BluePrintRenderer.renderBpToFile(bp, f"{n}_{'tu_' if tu else ''}bp")

    def test_balancer_gen_nxm(self):
        max_io_count = 10
        for tu in (False, True):
            for n in range(1, max_io_count + 1):
                for m in range(1, max_io_count + 1):
                    with self.subTest(n=n, m=m, tu=tu):
                        bp = BalancerBlueprint_Book.make_NxM(n, m, tu=tu)
                        bp_name = f"{n}x{m}_{'tu_' if tu else ''}bp"
                        BluePrintRenderer.renderBpToFile(bp, bp_name)
                        bp_filename = Path(common.output_folder) / f"{bp_name}.txt"
                        bp.to_file(bp_filename)

    @unittest.SkipTest
    def test_expandbplib(self):
        for filename in (Path("blueprint_book") / "balancers").glob("*.txt"):
            with self.subTest(msg=f"{filename.stem}"):

                has_level = False
                for level in BPEntity.belt_levels:
                    if level.name in filename.stem:
                        has_level = True
                        break
                if has_level:
                    logger.info(f"Skipping {filename.stem} because it has a level")
                    continue

                bp_str = filename.read_text(encoding="utf-8").strip()
                bp = BalancerBlueprint.from_bp_str(bp_str)

                level_letters = ["n", "f", "e", "t"]
                for i, level_letter in enumerate(level_letters):

                    if level_letter not in filename.stem:
                        continue

                    bp_name = filename.stem.split("_")[0]
                    level = BPEntity.belt_levels[i]

                    logger.info(f"Rendering {bp_name} at level {level.name}")

                    bp2 = copy.deepcopy(bp)
                    bp2.convert_level_to(level)
                    BluePrintRenderer.renderBpToFile(bp2, f"{bp_name}_{level.name}")
                    bp2.write_str_to_file(
                        Path(common.output_folder) / f"{bp_name}_{level.name}.txt"
                    )

    @unittest.SkipTest
    def test_completebplib(self):
        common.clear_output_folder()
        for n in range(2, 5):
            for level in BPEntity.belt_levels:
                with self.subTest(msg=f"{n}x{n}_{level.name}"):
                    bp = BalancerBlueprint_Book.make_NxN(n, level, force_inline=True)
                    BluePrintRenderer.renderBpToFile(bp, f"{n}x{n}_{level.name}")
                    bp.write_str_to_file(
                        Path(common.output_folder) / f"{n}x{n}_{level.name}.txt"
                    )

    @unittest.SkipTest
    def test_renderblueprintbook(self):
        blueprint_folders = BalancerBlueprint_Book.get_all_blueprint_strs()
        for folder, blueprint_strs in blueprint_folders.items():
            for bp_name, bp_str in blueprint_strs.items():
                bp = BalancerBlueprint.from_bp_str(bp_str)
                bp_path = Path(folder) / bp_name
                logger.info(f"Rendering {bp_name} to {bp_path}...")
                BluePrintRenderer.renderBpToFile(bp, str(bp_path))

    @unittest.SkipTest
    def test_split_taps_from_book(self):
        with open(BalancerBlueprint_Book.blueprint_book_folder / "tap_book.txt") as f:
            book_str = f.read()

        bps = BalancerBlueprint.decode_bp_book_str(book_str)
        for bp in bps:
            name = bp.label.replace(" ", "_").replace("-", "_").lower()
            logger.info(f"Writing {name}...")
            bp.write_str_to_file(Path(common.output_folder) / name)

    @unittest.SkipTest
    def test_export_tap_book(self):

        bp_strs = BalancerBlueprint_Book.get_blueprint_strs_from(BalancerBlueprint_Book.tap_folder).values()
        bps = [BalancerBlueprint.from_bp_str(bp_str) for bp_str in bp_strs]

        bp_book_str = BalancerBlueprint.make_blueprint_book_str(bps)

        with open(BalancerBlueprint_Book.blueprint_book_folder / "tap_book.txt", "w") as f:
            f.write(bp_book_str)

    @unittest.SkipTest
    def test_taps(self):
        common.clear_output_folder()
        for n in range(1, 16 * 3 + 5 + 1):
            for io_type in (BPEntity.IOType.INPUT, BPEntity.IOType.OUTPUT):
                with self.subTest(io_type=io_type, n=n):
                    bp = BalancerBlueprint_Book.get_tap(io_type, n)
                    BluePrintRenderer.renderBpToFile(bp, f"tap_{io_type}_{n}")

    # @unittest.SkipTest
    def test_make_out_taps(self):
        common.clear_output_folder()
        bp_strs = BalancerBlueprint_Book.get_blueprint_strs_from(BalancerBlueprint_Book.tap_folder)
        bps = {bp_name: BalancerBlueprint.from_bp_str(bp_str) for bp_name, bp_str in bp_strs.items()}
        for bp_name, bp in bps.items():
            if "in_" not in bp_name:
                continue
            bp.reverse()
            bp.flip(BPEntity.Axis.HORIZONTAL)
            new_name = bp_name.replace("in_", "out_")
            logger.info(f"Writing {new_name}")
            bp.write_str_to_file(BalancerBlueprint_Book.tap_folder / new_name)

    @unittest.SkipTest
    def test_interchanges(self):

        max_height = 26

        for bl in BPEntity.belt_levels:
            for h in range(2, max_height + 1, 2):
                with self.subTest(level=bl.name, height=h):

                    start = time.time()

                    logger.info(
                        f"Making interchange of height {h} with {bl.name} belts"
                    )

                    sat_bps = []

                    for w in range(2, 50):
                        logger.info(f"{h}h: trying w = {w}")

                        run_start = time.time()

                        sat_bps = interchange.interchange(
                            w, h, underground_length=bl.underground_length
                        )

                        td_str = str(
                            datetime.timedelta(seconds=(time.time() - run_start))
                            // 1000000
                            * 1000000
                        )

                        if len(sat_bps) > 0:
                            logger.info(
                                f"Found solution for {h}x{w} with {bl.name} belts in {td_str}"
                            )
                            break

                        logger.info(
                            f"No solutions found for {h}x{w} with {bl.name} belts in {td_str}"
                        )

                    self.assertGreater(
                        len(sat_bps),
                        0,
                        msg=f"No solutions found for {h}x{w} with {bl.name} belts",
                    )

                    ichange_name = f"ichange_{h}_{bl.name}"
                    bp_str = blueprint.blueprint_encode(sat_bps[0], level=bl.name)[0]

                    bp = BalancerBlueprint.from_bp_str(bp_str)
                    bp.write_str_to_file(
                        Path(common.output_folder) / f"{ichange_name}.txt"
                    )
                    BluePrintRenderer.renderBpToFile(bp, ichange_name)

                    td_str = str(
                        datetime.timedelta(seconds=(time.time() - start))
                        // 1000000
                        * 1000000
                    )
                    logger.info(f"Generated interchange of height {h} in {td_str}")


class BlueprintRendererTests(unittest.TestCase):
    def test_render(self):
        blueprint_strs = BalancerBlueprint_Book.get_blueprint_strs_from(
            BalancerBlueprint_Book.test_bp_folder
        )
        for bp_name, bp_str in blueprint_strs.items():
            logger.info(f"Rendering {bp_name}...")
            bp = BalancerBlueprint.from_bp_str(bp_str)
            BluePrintRenderer.renderBpToFile(bp, f"{bp_name}")


if __name__ == "__main__":
    unittest.main()
