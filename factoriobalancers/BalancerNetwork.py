import copy
import os
import sys
from argparse import ArgumentError
from pathlib import Path
from typing import Optional

import networkx
import z3

from factoriobalancers import BPEntity
from factoriobalancers import common
from factoriobalancers.Belt import Belt, ColorStrategy
from factoriobalancers.Node import Node
from factoriobalancers.Splitter import Splitter

logger = common.setup_logger(__name__)

try:
    from graphviz import Digraph
except ModuleNotFoundError:
    logger.error('"graphviz" not installed: network rendering will not work')
    sys.exit(1)


class BalancerNetwork:

    default_img_filename = "Network"

    # when generating false oversupply, go over by this amount
    oversupply_amt = common.diff_threshold_iter

    def __init__(self):
        self.belts: list[Belt] = list()
        self.nodes: list[Node] = list()

        self.z3solver = None
        self.total_throughput_var = None

    def equivalent_to(self, other: BalancerNetwork) -> bool:
        # true if this balancer is isomorphic to other
        this_nx = self.to_networkx()
        other_nx = other.to_networkx()

        belt_eq = networkx.algorithms.isomorphism.categorical_multiedge_match(
            ["source_priority", "dest_priority"], [False, False]
        )

        return networkx.is_isomorphic(this_nx, other_nx, edge_match=belt_eq)

    def to_networkx(self) -> networkx.MultiDiGraph:
        ans = networkx.MultiDiGraph()
        for belt in self.belts:
            ans.add_node(belt.source, name=str(belt.source))
            ans.add_node(belt.dest, name=str(belt.dest))
            ans.add_edge(
                belt.source,
                belt.dest,
                source_priority=belt.source_priority,
                dest_priority=belt.dest_priority,
            )
        return ans

    def postprocess_nodes(self, optimize: bool = True, re_mark_ios: bool = False):

        logger.debug(f"postprocess_nodes called, {optimize=}, {re_mark_ios=}")

        self.z3solver = None
        self.total_throughput_var = None

        self.nodes = set()

        for belt in self.belts:
            self.nodes.add(belt.source)
            self.nodes.add(belt.dest)

        self.nodes = list(self.nodes)

        # if any inputs have been marked, skip IO detection
        IOs_marked = any([x.source.is_input for x in self.belts])

        if re_mark_ios:
            logger.debug(
                "Re-marking IOs, Will mark any detected input or output nodes using the respective flag"
            )
            self.mark_ios()
        elif IOs_marked:
            logger.debug(
                "IO markings detected, will not re-mark any detected input or output nodes"
            )
        else:
            logger.debug(
                "Will mark any detected input or output nodes using the respective flag"
            )
            self.mark_ios()

        self.trim_nodes()

        if optimize:
            self.optimize()

        self.check_nodes()

    def opt_loop_flow(self):

        balancer_input = None
        balancer_output = None

        if self.get_num_inputs() == 1:
            balancer_input = self.get_inputs()[0]

        if self.get_num_outputs() == 1:
            balancer_output = self.get_outputs()[0]

        if balancer_input is None and balancer_output is None:
            # this only applies:
            # 1. output priorities for N:1 balancers
            # 2. input priorities for 1:N balancers
            return

        if balancer_input is not None and balancer_output is not None:
            # this is a 1x1 balancer, what are we doing here
            return

        # input priority procedure:
        # find any cycles in the balancer
        # for each cycle, find any belts which input to the cycle at some point,
        # that have a path to an input that does NOT involve any of the nodes of the cycle
        # these belts are pure inputs to that cycle, and should be prioritized
        # assuming the balancer has only one input overall

        # output priority procedure is the same, but looking for pure OUTPUTS from a cycle

        nx_graph = self.to_networkx()

        cycles = list(networkx.simple_cycles(nx_graph))

        for cycle in cycles:

            logger.debug(", ".join(str(x) for x in cycle))

            graph_sans_cycle = nx_graph.copy()

            for node in cycle:
                logger.debug(f"removing node {node}")
                graph_sans_cycle.remove_node(node)

            for node in cycle:
                splitter = self.get_splitter(node)

                if balancer_input is not None:
                    for belt in splitter.inputs:
                        if belt.source in cycle:
                            # this belt is part of the cycle, ignore
                            continue
                        if belt != balancer_input and (
                            (balancer_input.dest in cycle)
                            or (
                                not networkx.has_path(
                                    graph_sans_cycle, balancer_input.dest, belt.source
                                )
                            )
                        ):
                            # without the cycle, no path to this belt
                            # so this belt isn't a "pure" input, meaning the input
                            # had to pass through the cycle before it got here anyways
                            # (skip this check if the input belt we're checking is literally the balancer input--
                            # this path check would fail but this is a pure input in that case)
                            # (also skip this check if the input splitter is literally part of the cycle--
                            # in that case we only want to hit the input splitter with a priority)
                            continue
                        # found pure input to a cycle. set priority
                        belt.dest_priority = True

                if balancer_output is not None:
                    for belt in splitter.outputs:
                        if belt.dest in cycle:
                            # this belt is part of the cycle, ignore
                            continue
                        if belt != balancer_output and (
                            not networkx.has_path(
                                graph_sans_cycle, balancer_output.source, belt.dest
                            )
                        ):
                            # without the cycle, no path to this belt
                            # so this belt isn't a "pure" output, meaning the belt
                            # had to pass through the cycle some more before it got to the balancer output
                            # (skip this check if the output belt we're checking is literally the balancer output--
                            # this path check would fail but this is a pure output in that case)
                            continue
                        # found pure output from a cycle. set priority
                        belt.source_priority = True

    def mark_ios(self):
        min_input_char = ord("A")
        max_input_char = ord("Z")
        input_char = min_input_char

        output_idx = 1
        for belt in self.belts:

            belt_is_input = len([x for x in self.belts if x.dest == belt.source]) == 0
            belt_is_output = len([x for x in self.belts if x.source == belt.dest]) == 0

            if belt_is_input:
                logger.debug(f"Marking {belt.source} as input {str(chr(input_char))}")
                belt.source.name = str(chr(input_char))
                belt.source.is_input = True
                input_char += 1
                if input_char > max_input_char:
                    raise RuntimeError(
                        f"Can't handle more than {max_input_char - min_input_char} inputs."
                    )
            else:
                belt.source.name = ""
                belt.source.is_input = False

            if belt_is_output:
                logger.debug(f"Marking {belt.dest} as output O{output_idx}")
                belt.dest.name = f"O{output_idx}"
                belt.dest.is_output = True
                output_idx += 1
            else:
                belt.dest.name = ""
                belt.dest.is_output = False

    def check_nodes(self):

        for node in self.nodes:
            same_names = [x for x in self.nodes if str(x) == str(node)]
            if len(same_names) > 1:
                logger.error(f"Error: {node} has a duplicate in the node list. Nodes:")
                for n in self.nodes:
                    logger.error(f"{str(n)} ({hash(n)}) ({id(n)})")
                logger.error("same_names:")
                for n in same_names:
                    logger.error(f"{str(n)} ({hash(n)}) ({id(n)})")
                raise AssertionError(f"{node} has a duplicate in the node list.")

        for node in self.nodes:
            try:
                splitter = self.get_splitter(node)
            except ArgumentError:
                continue
            if len(splitter.inputs) > 2:
                raise AssertionError(
                    f"Error: {node} has more than 2 inputs. This balancer is illegal."
                )

            outputs = splitter.outputs
            if len(outputs) > 2:
                raise AssertionError(
                    f"Error: {node} has more than 2 outputs. This balancer is illegal."
                )

    def trim_nodes(self):

        nx_graph = self.to_networkx()

        nodes_to_remove = []
        belts_to_remove = []

        input_nodes = [x.source for x in self.get_inputs()]
        output_nodes = [x.dest for x in self.get_outputs()]
        internal_nodes = [
            x for x in self.nodes if x not in input_nodes and x not in output_nodes
        ]

        # key is Node
        # value is bool
        connects_to_inputs = {x: False for x in internal_nodes}
        connects_to_outputs = {x: False for x in internal_nodes}

        for in_node in input_nodes:
            for med_node in internal_nodes:
                if connects_to_inputs[med_node]:
                    # already found input connection
                    continue
                connects_to_inputs[med_node] = networkx.has_path(
                    nx_graph, in_node, med_node
                )

        for out_node in output_nodes:
            for med_node in internal_nodes:
                if connects_to_outputs[med_node]:
                    # already found input connection
                    continue
                connects_to_outputs[med_node] = networkx.has_path(
                    nx_graph, med_node, out_node
                )

        for med_node in internal_nodes:
            if connects_to_inputs[med_node] and connects_to_outputs[med_node]:
                continue

            nodes_to_remove.append(med_node)

            # queue all connected belts for deletion
            splitter = self.get_splitter(med_node)
            belts_to_remove.extend(splitter.inputs)
            belts_to_remove.extend(splitter.outputs)

        belts_to_remove = list(set(belts_to_remove))

        for node in nodes_to_remove:
            logger.debug(f"Trimming node {node}")
            self.nodes.remove(node)
        for belt in belts_to_remove:
            logger.debug(f"Trimming belt {belt}")
            self.belts.remove(belt)

    def optimize(self):
        nodes_to_remove = []
        belts_to_remove = []
        for node in self.nodes:
            outputs = self.get_splitter(node).outputs
            if len(outputs) == 2 and outputs[0].dest == outputs[1].dest:
                logger.debug(f"Splitters outputs go to same spot: {outputs[0]}")
                nodes_to_remove.append(outputs[0].dest)
                belts_to_remove.extend(outputs)
                splitter_to_remove = self.get_splitter(outputs[0].dest)
                for b in splitter_to_remove.outputs:
                    b.source = node

        for node in nodes_to_remove:
            logger.debug(f"optimizing out node {node}")
            self.nodes.remove(node)
        for belt in belts_to_remove:
            logger.debug(f"optimizing out belt {belt}")
            self.belts.remove(belt)

    @staticmethod
    def combine_endtoend(
        upstream: BalancerNetwork,
        downstream: Optional[BalancerNetwork] = None,
        optimize: bool = True,
        upstream_net_map: Optional[dict[BPEntity.BPEntity, Belt | Node]] = None,
        downstream_net_map: Optional[dict[BPEntity.BPEntity, Belt | Node]] = None,
    ) -> BalancerNetwork:

        if downstream is None:
            downstream = upstream

        ans = copy.deepcopy(upstream)
        downstream_copy = copy.deepcopy(downstream)

        return BalancerNetwork.combine_endtoend_inplace(
            ans,
            downstream_copy,
            optimize=optimize,
            upstream_net_map=upstream_net_map,
            downstream_net_map=downstream_net_map,
        )

    @staticmethod
    def combine_endtoend_inplace(
        upstream: BalancerNetwork,
        downstream: BalancerNetwork,
        optimize: bool = True,
        upstream_net_map: Optional[dict[BPEntity.BPEntity, Belt | Node]] = None,
        downstream_net_map: Optional[dict[BPEntity.BPEntity, Belt | Node]] = None,
    ) -> BalancerNetwork:

        assert downstream != upstream

        upstream_output_belts = upstream.get_outputs()
        downstream_input_belts = downstream.get_inputs()

        def rank_bpe(arg: BPEntity.BPEntity) -> int:
            return arg.pos_x + arg.pos_y

        if (
            upstream_net_map is not None
            and len(upstream_output_belts) > 1
            and len(upstream_net_map.keys()) > 0
        ):
            upstream_output_belts.sort(
                key=lambda x: rank_bpe(
                    [k for k, v in upstream_net_map.items() if v == x.dest][0]
                )
            )

        if (
            downstream_net_map is not None
            and len(downstream_input_belts) > 1
            and len(downstream_net_map.keys()) > 0
        ):
            downstream_input_belts.sort(
                key=lambda x: rank_bpe(
                    [k for k, v in downstream_net_map.items() if v == x.source][0]
                )
            )

        # unmark I/Os in stitching layer, will be trimmed if not connected
        for belt in upstream_output_belts:
            belt.dest.is_output = False

        for belt in downstream_input_belts:
            belt.dest.is_input = False

        # assert len(upstream_output_belts) == len(downstream_input_belts)

        num_e2e_conns = min(len(upstream_output_belts), len(downstream_input_belts))

        # connect all upstream output to all downstream inputs using a dummy splitter
        for belt_idx in range(num_e2e_conns):

            output_belt = upstream_output_belts[belt_idx]
            input_belt = downstream_input_belts[belt_idx]

            logger.debug(f"Connecting {input_belt} to {output_belt}")

            if (
                upstream_net_map is not None
                and downstream_net_map is not None
                and len(upstream_net_map.keys()) > 0
                and len(downstream_net_map.keys()) > 0
            ):
                in_ent = [
                    k for k, v in upstream_net_map.items() if v == output_belt.dest
                ][0]
                out_ent = [
                    k for k, v in downstream_net_map.items() if v == input_belt.source
                ][0]
                logger.info(
                    f"{in_ent.pos_x}, {in_ent.pos_y} <- {out_ent.pos_x}, {out_ent.pos_y}"
                )

            output_belt.dest = input_belt.dest
            output_belt.dest_priority = input_belt.dest_priority

        for belt in downstream.belts:
            if belt.is_input():
                continue
            upstream.belts.append(belt)

        upstream.postprocess_nodes(optimize)
        return upstream

    @staticmethod
    def make_tap_loop(
        simple_balancer: BalancerNetwork, rebalancer: Optional[BalancerNetwork] = None
    ) -> BalancerNetwork:

        if rebalancer is None:
            if simple_balancer.get_num_inputs() != simple_balancer.get_num_outputs():
                raise RuntimeError("make_tap_loop: no rebalancer provided, but forward balancer is "
                                   f"{simple_balancer.get_num_inputs()}x{simple_balancer.get_num_outputs()}.")
            rebalancer = simple_balancer

        assert simple_balancer.get_num_outputs() == rebalancer.get_num_inputs()
        assert rebalancer.get_num_outputs() == simple_balancer.get_num_inputs()

        ans = copy.deepcopy(simple_balancer)
        excess_rebalancer = copy.deepcopy(rebalancer)

        pri_in_nodes = []

        for belt in ans.get_inputs():
            # insert a new splitter into the input path, we'll use it later to reconnect the rebalancer
            pri_in_node = Node()
            ans.belts.append(Belt(belt.source, pri_in_node, dest_priority=True))
            belt.source = pri_in_node
            pri_in_nodes.append(pri_in_node)

        pri_out_nodes = []

        for belt in ans.get_outputs():
            # insert a new splitter into the output path, we'll use it later to source the rebalancer
            pri_out_node = Node()
            ans.belts.append(Belt(pri_out_node, belt.dest, source_priority=True))
            belt.dest = pri_out_node
            pri_out_nodes.append(pri_out_node)

        input_idx = 0
        output_idx = 0
        for belt in excess_rebalancer.belts:
            if belt.is_input():
                belt.source = pri_out_nodes[output_idx]
                output_idx += 1
            if belt.is_output():
                belt.dest = pri_in_nodes[input_idx]
                input_idx += 1
            ans.belts.append(belt)

        ans.postprocess_nodes()
        return ans

    @staticmethod
    def combine_sidebyside(sub_balancer: BalancerNetwork) -> BalancerNetwork:
        ans = copy.deepcopy(sub_balancer)
        sideB = copy.deepcopy(sub_balancer)

        num_sub_balancer_outputs = len(ans.get_outputs())

        assert len(sideB.get_outputs()) == num_sub_balancer_outputs

        sideA_outputs = ans.get_outputs()
        sideB_outputs = sideB.get_outputs()

        for belt in sideB.belts:
            ans.belts.append(belt)

        for i in range(num_sub_balancer_outputs):
            sideA_output = sideA_outputs[i]
            sideB_output = sideB_outputs[i]

            merge_node = Node()
            new_out_node_1 = sideB_output.dest
            new_out_node_2 = sideA_output.dest

            sideA_output.dest = merge_node
            sideB_output.dest = merge_node

            # add belts going from the merge to the new output proxies
            ans.belts.append(Belt(merge_node, new_out_node_1))
            ans.belts.append(Belt(merge_node, new_out_node_2))

        ans.postprocess_nodes(re_mark_ios=True)
        return ans

    def loopback_ios(self, num_to_loop_back: int):

        if num_to_loop_back == 0:
            return

        assert num_to_loop_back <= self.get_num_inputs()
        assert num_to_loop_back <= self.get_num_outputs()

        inputs = self.get_inputs()
        outputs = self.get_outputs()

        belts_to_remove = []

        for i in range(num_to_loop_back):
            # output and input nodes will be garbage collected in postprocess
            outputs[i].dest = inputs[i].dest
            belts_to_remove.append(inputs[i])

        for belt in belts_to_remove:
            self.belts.remove(belt)

        self.postprocess_nodes()

    def get_solver(self) -> z3.Solver:

        if self.z3solver is not None:
            return self.z3solver

        self.z3solver = z3.Solver()
        logger.debug("populating z3 model of balancer...")

        for belt in self.belts:
            logger.debug(f"Belt {belt}")

            self.z3solver.assert_and_track(
                belt.supply_var() <= Belt.max_belt_val,
                f"{str(belt)}_s_lte_{Belt.max_belt_val}",
            )
            self.z3solver.assert_and_track(
                belt.supply_var() >= 0, f"{str(belt)}_s_gte_0"
            )
            self.z3solver.assert_and_track(
                belt.demand_var() <= Belt.max_belt_val,
                f"{str(belt)}_d_lte_{Belt.max_belt_val}",
            )
            self.z3solver.assert_and_track(
                belt.demand_var() >= 0, f"{str(belt)}_d_gte_0"
            )

            self.z3solver.assert_and_track(
                z3.Implies(belt.pushing_var(), belt.supply_var() == belt.demand_var()),
                f"{str(belt)}_sat_if_p",
            )

        for belt in self.get_inputs():
            self.z3solver.assert_and_track(
                belt.pushing_var() == False, f"{str(belt)}_p_false"  # noqa: E712
            )

        for node in self.nodes:
            try:
                splitter = self.get_splitter(node)
            except ArgumentError:
                logger.debug(f"Node {node} could not access splitter")
                continue

            logger.debug(f"Splitter {splitter}")

            splitter.populate_solver(self.z3solver)

        if common.use_quant_ext_vars:
            # force all input supplies and output demands to be quantized
            for belt in self.get_inputs():
                int_supply = z3.Int(f"{belt.varname()}_supply_int")
                self.z3solver.assert_and_track(
                    int_supply == belt.supply_var(),
                    f"{belt}_s_quant_{common.ext_var_quant_denom}",
                )

            for belt in self.get_outputs():
                int_demand = z3.Int(f"{belt.varname()}_demand_int")
                self.z3solver.assert_and_track(
                    int_demand == belt.demand_var(),
                    f"{belt}_d_quant_{common.ext_var_quant_denom}",
                )

        total_throughput_expr = z3.Sum([x.flow_var() for x in self.get_outputs()])
        self.total_throughput_var = z3.Real("total_throughput")
        self.z3solver.assert_and_track(
            total_throughput_expr == self.total_throughput_var, "total_throughput_expr"
        )

        logger.debug("Assertions:")
        for a in self.z3solver.assertions():
            logger.debug(a)

        return self.z3solver

    def set_to_model(self, model: Optional[z3.ModelRef] = None):

        if model is None:
            solver = self.get_solver()
            model = solver.model()
        
        logger.debug("Full model:")
        for assignment in model:
            logger.debug(f"{str(assignment)} = {model[assignment]}")
        for belt in self.belts:
            belt.supply = float(model[belt.supply_var()].as_fraction())
            belt.demand = float(model[belt.demand_var()].as_fraction())
            belt.pushing = bool(model[belt.pushing_var()])

    def get_splitter(self, node) -> Splitter:
        inputs = [x for x in self.belts if x.dest == node]
        outputs = [x for x in self.belts if x.source == node]

        if len(inputs) == 0 and len(outputs) == 0:
            raise ArgumentError(None, "No inputs or outputs")

        return Splitter(inputs, outputs)

    def get_inputs(self) -> list[Belt]:
        return [x for x in self.belts if x.is_input()]

    def get_outputs(self) -> list[Belt]:
        return [x for x in self.belts if x.is_output()]

    def get_num_outputs(self) -> int:
        return len(self.get_outputs())

    def get_num_inputs(self) -> int:
        return len(self.get_inputs())

    def get_internal_belts(self) -> list[Belt]:
        return [x for x in self.belts if not (x.is_input() or x.is_output())]

    def get_num_internal_belts(self) -> int:
        return len(self.get_internal_belts())

    def render_all_methods(self, name: str = default_img_filename) -> None:
        for cs in ColorStrategy:
            self.render(f"{name} ({ColorStrategy(cs)})", cs)

    def render(
        self,
        name: str = default_img_filename,
        color_strat: ColorStrategy = ColorStrategy.PRIORITY,
    ) -> None:
        g = Digraph(
            engine="dot",
            node_attr={"shape": "rect", "height": "0.4", "width": "0.5"},
            graph_attr={"rankdir": "BT"},
        )

        view_render = name == BalancerNetwork.default_img_filename

        if not Path.exists(Path(common.output_folder)):
            os.makedirs(common.output_folder)
        name = str(Path(common.output_folder) / name)

        input_splitters = [
            x for x in self.nodes if self.get_splitter(x).is_input_proxy()
        ]
        output_splitters = [
            x for x in self.nodes if self.get_splitter(x).is_output_proxy()
        ]
        middle_splitters = [
            x
            for x in self.nodes
            if x not in input_splitters and x not in output_splitters
        ]

        with g.subgraph() as s:
            s.attr(rank="source")
            for node in input_splitters:
                s.node(str(node))

        with g.subgraph() as s:
            s.attr(rank="sink")
            for node in output_splitters:
                s.node(str(node))

        with g.subgraph() as s:
            # s.attr(ordering='out')
            for node in middle_splitters:
                s.node(str(node))

        for belt in self.belts:
            g.edge(
                str(belt.source),
                str(belt.dest),
                label=belt.get_label(),
                color=belt.get_color(color_strat),
            )
        g.render(name, format="png", view=view_render, cleanup=True)

    def export_to_sat_network(self) -> str:

        belt_indices = dict()

        i = 2
        for belt in self.belts:
            if self.get_splitter(belt.source).is_input_proxy():
                belt_indices[belt] = 0
                continue
            if self.get_splitter(belt.dest).is_output_proxy():
                belt_indices[belt] = 1
                continue
            belt_indices[belt] = i
            i += 1

        sat_network_str = ""

        for node in self.nodes:
            splitter = self.get_splitter(node)
            if splitter.is_input_proxy() or splitter.is_output_proxy():
                continue

            input_line = " ".join([str(belt_indices[belt]) for belt in splitter.inputs])
            if len(splitter.inputs) == 1:
                input_line = "-1 " + input_line

            output_line = " ".join(
                [str(belt_indices[belt]) for belt in splitter.outputs]
            )
            if len(splitter.outputs) == 1:
                output_line = "-1 " + output_line

            line = input_line + " " + output_line
            sat_network_str += line + "\n"

        return sat_network_str
