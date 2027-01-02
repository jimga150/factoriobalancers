import base64
import copy
import json
import math
from pathlib import Path
import sys
from itertools import chain
from typing import Optional

import zlib

from factoriobalancers import BalancerBlueprint_Book, BalancerProofs
from factoriobalancers import BalancerNetwork_Book
from factoriobalancers import BluePrintRenderer
from factoriobalancers import common
from factorio_sat import belt_balancer, interchange, blueprint
from factoriobalancers.BPEntity import (
    Axis,
    BPEntity,
    Direction,
    Rotation,
    IOType,
    BeltLevel,
    major_version_offset_bits,
)
from factoriobalancers.BalancerNetwork import BalancerNetwork
from factoriobalancers.Belt import Belt
from factoriobalancers.Node import Node

logger = common.setup_logger(__name__)

EntityGrid = list[list[BPEntity]]


class NoSolutionsException(Exception):
    pass


class BalancerBlueprint:

    def __init__(self):

        # for importing/exporting only
        self.min_x = 0.5
        self.min_y = 0.5
        self.version = BPEntity.default_version
        self.description = None
        self.label = None
        self.icons = None

        self.width = 0
        self.height = 0
        self.orientation = None
        self.beltlevel = None

        self.network: Optional[BalancerNetwork] = None
        self.net_mapping: Optional[dict[BPEntity, Belt | Node]] = None

        self.entity_grid: EntityGrid = []

    @staticmethod
    def from_bp_str(bp_str: str) -> BalancerBlueprint:
        ans = BalancerBlueprint()
        ans.parse_bp_dict(BalancerBlueprint.decode_blueprint_str(bp_str))
        return ans

    @staticmethod
    def from_file(filepath: Path) -> BalancerBlueprint:
        if not filepath.is_file():
            raise RuntimeError(f"{filepath} is not a file, cannot load blueprint string.")
        with open(filepath, 'r') as f:
            bp_str = f.read()
        return BalancerBlueprint.from_bp_str(bp_str)

    @staticmethod
    def from_entity_grid(entity_grid: list[list[BPEntity]]) -> BalancerBlueprint:
        ans = BalancerBlueprint()
        ans.entity_grid = copy.deepcopy(entity_grid)
        ans.enumerate()
        return ans

    @staticmethod
    def combine_raw_lr(left_bp: BalancerBlueprint, right_bp: BalancerBlueprint, right_side_y_offset: int = 0) -> BalancerBlueprint:

        left_side_y_offset = 0
        if right_side_y_offset < 0:
            left_side_y_offset = -right_side_y_offset
            right_side_y_offset = 0

        new_width = left_bp.width + right_bp.width
        new_height = max(left_side_y_offset + left_bp.height, right_side_y_offset + right_bp.height)

        new_entity_grid: EntityGrid = [[BPEntity() for _ in range(new_width)] for _ in range(new_height)]

        for y in range(left_bp.height):
            for x in range(left_bp.width):
                new_entity_grid[y + left_side_y_offset][x] = left_bp.entity_grid[y][x]

        for y in range(right_bp.height):
            for x in range(right_bp.width):
                new_entity_grid[y + right_side_y_offset][x + left_bp.width] = right_bp.entity_grid[y][x]

        return BalancerBlueprint.from_entity_grid(new_entity_grid)

    @staticmethod
    def combine_raw_tb(top_bp: BalancerBlueprint, bot_bp: BalancerBlueprint, bot_x_offset: int = 0) -> BalancerBlueprint:

        top_x_offset = 0
        if bot_x_offset < 0:
            top_x_offset = -bot_x_offset
            bot_x_offset = 0

        new_width = max(top_x_offset + top_bp.width, bot_x_offset + bot_bp.width)
        new_height = top_bp.height + bot_bp.height

        new_entity_grid: EntityGrid = [[BPEntity() for _ in range(new_width)] for _ in range(new_height)]

        for y in range(top_bp.height):
            for x in range(top_bp.width):
                new_entity_grid[y][x + top_x_offset] = top_bp.entity_grid[y][x]

        for y in range(bot_bp.height):
            for x in range(bot_bp.width):
                new_entity_grid[y + top_bp.height][x + bot_x_offset] = bot_bp.entity_grid[y][x]

        return BalancerBlueprint.from_entity_grid(new_entity_grid)

    @staticmethod
    def get_interchange(height: int, beltLevel: BeltLevel) -> BalancerBlueprint:
        if height % 2:
            raise RuntimeError("Interchange height must be multiple of 2")

        interchange_bp_path = (
            BalancerBlueprint_Book.interchange_folder / f"ichange_{height}_{beltLevel.name}.txt"
        )

        if not interchange_bp_path.is_file():
            # i /could/ try to generate this on the fly but the largest ones cached already (26 high)
            # took about 2.5 hours to make apiece.
            # I'd rather not risk something actually trying to make a larger one
            # considering they may not realize what they're in for
            # If you need a larger one, see test_suite.py -> test_interchanges
            raise RuntimeError(
                f"No interchange found for height {height} and level {beltLevel.name}"
                f" (looking for {str(interchange_bp_path)})"
            )

        ans = BalancerBlueprint.from_file(interchange_bp_path)

        assert ans.beltlevel == beltLevel

        return ans

    @staticmethod
    def from_balancer_network(
        network: BalancerNetwork,
        bl: BeltLevel,
        group_inputs: bool = False,
        group_outputs: bool = False,
        prioritize_grouped_ios: bool = True,
        force_inline: bool = False,
    ) -> BalancerBlueprint:

        logger.info(
            f"Making blueprint straight from network: {network.get_num_inputs()}x{network.get_num_outputs()}"
        )

        if network.get_num_internal_belts() > 20:
            raise RuntimeError(f"Too many belts in network: {len(network.nodes)}")

        if common.debug:
            network.render("desired_network")

        sat_net_str = network.export_to_sat_network()
        logger.debug(f"SAT net string:\n{sat_net_str}")

        max_io_cnt = max(network.get_num_inputs(), network.get_num_outputs())

        if max_io_cnt == 1:
            return BalancerBlueprint_Book.make_1x1(bl)

        min_height = max_io_cnt
        max_height = max_io_cnt + 2

        if force_inline:
            if max_io_cnt % 2:
                max_height = max_io_cnt + 1
            else:
                max_height = max_io_cnt

        min_width = max_io_cnt
        max_width = max_io_cnt * 4

        if force_inline:
            max_width = max_io_cnt * 5

        dims_to_try = []
        for h in range(min_height, max_height + 1):
            for w in range(min_width, max_width + 1):
                if prioritize_grouped_ios and (
                    (not group_inputs) or (not group_outputs)
                ):
                    dims_to_try.append([h, w, True])
                dims_to_try.append([h, w, False])

        dims_to_try.sort(key=lambda x: (x[0] * x[1], not x[2]))

        for test_height, test_width, force_grouped_ios in dims_to_try:

            logger.info(
                f"Trying grid {test_width}wx{test_height}h, {'' if force_grouped_ios else 'not '}trying grouped I/Os"
            )
            sat_bps = belt_balancer.belt_balancer(
                sat_net_str,
                test_width,
                test_height,
                fast=True,
                ungroup_inputs=(not group_inputs) and (not force_grouped_ios),
                ungroup_outputs=(not group_outputs) and (not force_grouped_ios),
                underground_length=bl.underground_length,
            )

            if len(sat_bps) == 0:
                continue

            bp_str = blueprint.blueprint_encode(sat_bps[0], level=bl.name)[0]
            return BalancerBlueprint.from_bp_str(bp_str)

        raise NoSolutionsException("No Solutions Found")

    @staticmethod
    def combine_balancers_sidebyside(
        sub_bp: BalancerBlueprint, group_inputs: bool = False
    ) -> BalancerBlueprint:
        # align outputs (and optionally inputs) to either top of bottom corner
        # stamp two down, one flipped, so that all outputs (and optionally inputs) are in a row
        # add a prebaked interchange to the outputs, plus splitters and output belts

        sub_bp.rotate_to(Direction.RIGHT)

        bp_network, _ = sub_bp.get_network()

        prefix = f"sbs_{bp_network.get_num_inputs()}x{bp_network.get_num_outputs()}"

        logger.info(f"Combining balancers side by side: {prefix}")

        if common.debug:
            BluePrintRenderer.renderBpToFile(sub_bp, f"{prefix}_sub_bp")
            bp_network.render(f"{prefix}_sub_bp_network")

        # get version of sub_bp with I/Os aligned and locked to either top or bottom edge
        max_align_width = 15

        in_unaligned_y_coords = []
        for y in range(sub_bp.height):
            entity = sub_bp.entity_grid[y][0]
            if entity.is_input(sub_bp.width, sub_bp.height):
                in_unaligned_y_coords.append(y)

        out_unaligned_y_coords = []
        for y in range(sub_bp.height):
            entity = sub_bp.entity_grid[y][-1]
            if entity.is_output(sub_bp.width, sub_bp.height):
                out_unaligned_y_coords.append(y)

        align_params = [
            (
                IOType.INPUT,
                Direction.UP,
                list(range(bp_network.get_num_inputs())),
                in_unaligned_y_coords,
            ),
            (
                IOType.INPUT,
                Direction.DOWN,
                list(range(sub_bp.height - 1, sub_bp.height - bp_network.get_num_inputs() - 1, -1)),
                in_unaligned_y_coords,
            ),
            (
                IOType.OUTPUT,
                Direction.UP,
                list(range(bp_network.get_num_outputs())),
                out_unaligned_y_coords,
            ),
            (
                IOType.OUTPUT,
                Direction.DOWN,
                list(range(sub_bp.height - 1, sub_bp.height - bp_network.get_num_outputs() - 1, -1)),
                out_unaligned_y_coords,
            ),
        ]

        align_bps: dict[tuple[IOType, Direction], BalancerBlueprint] = {}

        for io_type, align_dir, aligned_y_coords, unaligned_y_coords in align_params:

            logger.debug(
                f"Making alignment bp: {io_type=}, {align_dir=}, {aligned_y_coords=}, {unaligned_y_coords=}"
            )

            align_name = (
                ("in" if io_type == IOType.INPUT else "out")
                + "_"
                + ("top" if align_dir == Direction.UP else "bottom")
            )

            if (not group_inputs) and io_type == IOType.INPUT:
                logger.debug(f"group_inputs set False, skipping {align_name}")
                align_bps[(io_type, align_dir)] = BalancerBlueprint()
                continue

            aligned_unaligned_mismatch = False
            for y in aligned_y_coords:
                if y not in unaligned_y_coords:
                    aligned_unaligned_mismatch = True
                    break

            if not aligned_unaligned_mismatch:
                logger.debug(
                    f"aligned_y_coords is the same as unaligned_y_coords. skipping {align_name}"
                )
                align_bps[(io_type, align_dir)] = BalancerBlueprint()
                continue

            if io_type == IOType.OUTPUT:
                in_y_coords = unaligned_y_coords
                out_y_coords = aligned_y_coords
            else:
                in_y_coords = aligned_y_coords
                out_y_coords = unaligned_y_coords

            for w in range(1, max_align_width + 1):
                logger.info(f"Trying {align_name} alignment spacing of {w}")
                logger.debug(f"{in_y_coords=}, {out_y_coords=}")

                sat_bps = interchange.io_aligner(
                    in_y_coords,
                    out_y_coords,
                    w,
                    sub_bp.height,
                    sub_bp.beltlevel.underground_length,
                    inputs_straight=(io_type == IOType.INPUT),
                )

                if len(sat_bps) > 0:
                    logger.info(
                        f"SBS: {align_name} alignment solution found for width = {w}"
                    )
                    break

            if len(sat_bps) == 0:
                raise NoSolutionsException(
                    f"SBS: no {align_name} alignment solutions found for width <= {max_align_width} (aligning {len(in_y_coords)} I/Os)"
                )

            bp_str = blueprint.blueprint_encode(
                sat_bps[0], level=sub_bp.beltlevel.name
            )[0]
            bp = BalancerBlueprint.from_bp_str(bp_str)

            if common.debug:
                BluePrintRenderer.renderBpToFile(bp, f"{prefix}_{align_name}_align")

            align_bps[(io_type, align_dir)] = bp

        top_align_width = (
            align_bps[(IOType.INPUT, Direction.UP)].width
            + align_bps[(IOType.OUTPUT, Direction.UP)].width
        )
        bottom_align_width = (
            align_bps[(IOType.INPUT, Direction.DOWN)].width
            + align_bps[(IOType.OUTPUT, Direction.DOWN)].width
        )

        logger.debug(f"Top alignment width: {top_align_width}")
        logger.debug(f"Bottom alignment width: {bottom_align_width}")

        if top_align_width > bottom_align_width:
            # use alignment to bottom edge
            align_dir = Direction.DOWN
        else:
            # use alignment to top edge
            align_dir = Direction.UP

        in_align_bp = align_bps[(IOType.INPUT, align_dir)]
        out_align_bp = align_bps[(IOType.OUTPUT, align_dir)]

        if common.debug:
            BluePrintRenderer.renderBpToFile(in_align_bp, f"{prefix}_in_align_bp")
            BluePrintRenderer.renderBpToFile(out_align_bp, f"{prefix}_out_align_bp")

        def find_lowest_io_of(bp: BalancerBlueprint, io_type: IOType):
            for y in range(0, bp.height):
                if io_type == IOType.INPUT:
                    entity = bp.entity_grid[y][0]
                    if entity.is_input(bp.width, bp.height):
                        return y
                else:
                    entity = bp.entity_grid[y][-1]
                    if entity.is_output(bp.width, bp.height):
                        return y

            raise RuntimeError(f"SBS: cannot find {str(io_type)} of blueprint")

        if group_inputs and in_align_bp.width > 0:
            iabp_y = find_lowest_io_of(in_align_bp, IOType.OUTPUT)
            sbp_y = find_lowest_io_of(sub_bp, IOType.INPUT)
            iabp_y_offset = iabp_y - sbp_y
        else:
            iabp_y_offset = 0

        if out_align_bp.width > 0:
            oabp_y = find_lowest_io_of(out_align_bp, IOType.INPUT)
            sbp_y = find_lowest_io_of(sub_bp, IOType.OUTPUT)
            oabp_y_offset = oabp_y - sbp_y
        else:
            oabp_y_offset = 0

        new_height = sub_bp.height
        new_width = in_align_bp.width + sub_bp.width + out_align_bp.width

        new_entity_grid: EntityGrid = []
        for y in range(new_height):
            new_entity_grid.append([])
            for x in range(new_width):

                if x < in_align_bp.width:
                    iabp_y = y + iabp_y_offset
                    if 0 <= iabp_y < in_align_bp.height:
                        entity = in_align_bp.entity_grid[iabp_y][x]
                    else:
                        entity = BPEntity()
                elif x < in_align_bp.width + sub_bp.width:
                    entity = sub_bp.entity_grid[y][x - in_align_bp.width]
                else:
                    oabp_y = y + oabp_y_offset
                    if 0 <= oabp_y < out_align_bp.height:
                        entity = out_align_bp.entity_grid[oabp_y][
                            x - in_align_bp.width - sub_bp.width
                        ]
                    else:
                        entity = BPEntity()

                new_entity_grid[-1].append(entity)

        sub_bp_aligned = BalancerBlueprint.from_entity_grid(new_entity_grid)

        if common.debug:
            BluePrintRenderer.renderBpToFile(sub_bp_aligned, f"{prefix}_sub_bp_aligned")

        # flip it and double it such that the I/Os are grouped
        # pin an interchange on the end
        # put splitters after that, and belts after that
        sub_bp_aligned_flipped = copy.deepcopy(sub_bp_aligned).flip(Axis.VERTICAL)

        if common.debug:
            BluePrintRenderer.renderBpToFile(
                sub_bp_aligned_flipped, f"{prefix}_sub_bp_aligned_flipped"
            )

        if align_dir == Direction.DOWN:
            top_bp = sub_bp_aligned
            bot_bp = sub_bp_aligned_flipped
        else:
            top_bp = sub_bp_aligned_flipped
            bot_bp = sub_bp_aligned

        if common.debug:
            BluePrintRenderer.renderBpToFile(top_bp, f"{prefix}_top_bp")
            BluePrintRenderer.renderBpToFile(bot_bp, f"{prefix}_bot_bp")

        ichange = BalancerBlueprint.get_interchange(
            bp_network.get_num_outputs() * 2, sub_bp_aligned.beltlevel
        )
        splitter = BalancerBlueprint_Book.make_splitter_head(Direction.RIGHT, sub_bp_aligned.beltlevel)
        belt = BalancerBlueprint_Book.make_belt(Direction.RIGHT, sub_bp_aligned.beltlevel)

        new_height = sub_bp_aligned.height * 2
        new_width = sub_bp_aligned.width + ichange.width + 2

        new_entity_grid = []
        for y in range(new_height):

            new_entity_grid.append([])

            # y coord of interchange (also applies to splitter column)
            ichange_y = y - top_bp.height + bp_network.get_num_outputs()

            for x in range(new_width):
                if x < sub_bp_aligned.width:
                    if y < top_bp.height:
                        entity = top_bp.entity_grid[y][x]
                    else:
                        entity = bot_bp.entity_grid[y - top_bp.height][x]
                elif x < sub_bp_aligned.width + ichange.width:
                    if 0 <= ichange_y < ichange.height:
                        ichange_x = x - sub_bp_aligned.width
                        entity = ichange.entity_grid[ichange_y][ichange_x]
                    else:
                        # outside if interchange grid, just make it empty
                        entity = BPEntity()
                elif x == sub_bp_aligned.width + ichange.width:
                    # splitter column
                    if 0 <= ichange_y < ichange.height and ichange_y % 2:
                        # only add splitters on odd rows of interchange
                        entity = splitter
                    else:
                        # outside of interchange grid y, or splitter cap, just make it empty
                        entity = BPEntity()
                elif x == sub_bp_aligned.width + ichange.width + 1:
                    # splitter column
                    if 0 <= ichange_y < ichange.height:
                        # only add splitters on odd rows of interchange
                        entity = belt
                    else:
                        # outside of interchange grid y, just make it empty
                        entity = BPEntity()
                else:
                    raise RuntimeError("SBS interchange stiching: x out of range")

                new_entity_grid[-1].append(entity)

        ans = BalancerBlueprint.from_entity_grid(new_entity_grid)

        if common.debug:
            BluePrintRenderer.renderBpToFile(ans, f"{prefix}_sbs_soln")

        return ans

    def get_io_range(self, io_type: IOType) -> tuple[int, int]:

        x_coord = 0 if io_type == IOType.INPUT else -1

        def get_first_io_from(direction: Direction):
            r = range(self.height) if direction == Direction.UP else range(self.height - 1, -1, -1)
            for y in r:
                entity = self.entity_grid[y][x_coord]
                if entity.empty:
                    continue
                if not (
                    (io_type == IOType.INPUT and entity.is_input(self.width, self.height))
                    or (io_type == IOType.OUTPUT and entity.is_output(self.width, self.height))
                ):
                    continue
                return y
            raise RuntimeError(f"Couldnt find {io_type} from {direction}")

        min_y = get_first_io_from(Direction.UP)
        max_y = get_first_io_from(Direction.DOWN)

        return min_y, max_y

    @staticmethod
    def combine_balancers_endtoend(
        upstream: BalancerBlueprint, downstream: Optional[BalancerBlueprint] = None
    ) -> BalancerBlueprint:
        # connect upstream balancer outputs to downstream balancer inputs
        # assumes upstream balancer outputs, as well as the downstream balancer inputs, are all grouped together

        # turn to face L->R
        upstream.rotate_to(Direction.RIGHT)

        if downstream is None:
            # we can't just reference shallowly, later network operations require these pointers be distinct
            downstream = copy.deepcopy(upstream)
        elif downstream != upstream:
            downstream.rotate_to(Direction.RIGHT)

        if common.debug:
            BluePrintRenderer.renderBpToFile(upstream, "ce2e_upstream")
            BluePrintRenderer.renderBpToFile(downstream, "ce2e_downstream")

        u_net, u_map = upstream.get_network()
        d_net, d_map = downstream.get_network()

        logger.info(
            f"Combining balancers end to end: {u_net.get_num_inputs()}x{u_net.get_num_outputs()}->"
            f"{d_net.get_num_inputs()}x{d_net.get_num_outputs()}"
        )

        if common.debug:
            u_net.render("u_net")
            d_net.render("d_net")

        # check if upstream has outputs grouped
        u_out_min_y, u_out_max_y = upstream.get_io_range(IOType.OUTPUT)
        output_span = u_out_max_y - u_out_min_y + 1
        if output_span != u_net.get_num_outputs():
            raise RuntimeError(
                f"E2E: Outputs of upstream blueprint span {output_span} tiles, "
                f"expected {u_net.get_num_outputs()} (use group_outputs)"
            )

        # check if downstream has inputs grouped
        d_in_min_y, d_in_max_y = downstream.get_io_range(IOType.INPUT)
        input_span = d_in_max_y - d_in_min_y + 1
        if input_span != d_net.get_num_inputs():
            raise RuntimeError(
                f"E2E: Inputs of downstream blueprint span {input_span} tiles, "
                f"expected {d_net.get_num_inputs()} (use group_inputs)"
            )

        # find Y offset between upstream and downstream IO tops

        # Y offset of downstream balancer so the top of its interface lines up with the top of the upstream interface
        # if this is negative, the upstream balancer instead must be offset by this magnitude
        downstream_y_offset = u_out_min_y - d_in_min_y

        # upstream y offset, positive if downstream y offset is negative, else 0
        upstream_y_offset = max(-downstream_y_offset, 0)

        # make this 0 if it was negative
        downstream_y_offset = max(downstream_y_offset, 0)

        # find X offset for downstream to connect to upstream
        downstream_x_offset = upstream.width
        upstream_x_offset = 0

        # remove belts from the wider balancer interface, from the bottom, until it matches the interface width of the other

        if d_net.get_num_inputs() > u_net.get_num_outputs():
            wider_balancer = downstream
            w_net = d_net
            w_net_map = d_map
            w_iface_max_y = d_in_max_y
            w_iface_min_y = d_in_min_y
            w_iface_x = 0
            narrow_span = output_span
        elif d_net.get_num_inputs() < u_net.get_num_outputs():
            wider_balancer = upstream
            w_net = u_net
            w_net_map = u_map
            w_iface_max_y = u_out_max_y
            w_iface_min_y = u_out_min_y
            w_iface_x = -1
            narrow_span = input_span
        else:
            wider_balancer = None
            w_net = None
            w_net_map = None
            w_iface_max_y = None
            w_iface_min_y = None
            w_iface_x = None
            narrow_span = None

        if wider_balancer is not None:
            # mark unnecessary IO nodes as dangling
            for y in range(w_iface_min_y + narrow_span, w_iface_max_y + 1):
                io_node: Node = w_net_map[wider_balancer.entity_grid[y][w_iface_x]]
                io_node.is_output = False
                io_node.is_input = False

            # trim the balancer network to remove them as well as any nodes/belts that would be dangling as a result
            w_net.trim_nodes()

            # trim the blueprint to the trimmed net
            wider_balancer.trim_to_network(w_net)

        # place in new entity grid
        new_height = max(upstream.height, downstream.height) + max(
            upstream_y_offset, downstream_y_offset
        )
        new_width = upstream.width + downstream.width

        new_entity_grid: EntityGrid = []
        for y in range(new_height):
            new_entity_grid.append([])
            for x in range(new_width):
                new_entity_grid[-1].append(BPEntity())

        for y in range(upstream.height):
            for x in range(upstream.width):
                new_entity_grid[y + upstream_y_offset][x + upstream_x_offset] = (
                    upstream.entity_grid[y][x]
                )

        for y in range(downstream.height):
            for x in range(downstream.width):
                new_entity_grid[y + downstream_y_offset][x + downstream_x_offset] = (
                    downstream.entity_grid[y][x]
                )

        # make BP
        ans = BalancerBlueprint.from_entity_grid(new_entity_grid)

        partial_bp_name = "e2e_soln"
        logger.debug(f"E2E: ans BP str rendering to {partial_bp_name}")
        if common.debug:
            BluePrintRenderer.renderBpToFile(ans, partial_bp_name)

        # get network, ensure it meets balancer standards and has right IO counts
        ans_net, _ = ans.get_network()

        if common.debug:
            ans_net.render("ans_net")

        return ans

    def __str__(self):
        dir_graph = "Direction graph:\n"
        dir_graph += "-" * (self.width * 2 + 1)
        dir_graph += "\n"
        for y in range(self.height):
            dir_graph += "|"
            for x in range(self.width):
                curr_dir = self.entity_grid[y][x].direction
                if curr_dir == Direction.UP:
                    dir_graph += "^"
                elif curr_dir == Direction.DOWN:
                    dir_graph += "v"
                elif curr_dir == Direction.LEFT:
                    dir_graph += "<"
                elif curr_dir == Direction.RIGHT:
                    dir_graph += ">"
                else:
                    dir_graph += "0"
                dir_graph += "|"
            dir_graph += "\n"
            dir_graph += "-" * (self.width * 2 + 1)
            dir_graph += "\n"

        rot_graph = "Rotation graph:\n"
        rot_graph += "-" * (self.width * 2 + 1)
        rot_graph += "\n"
        for y in range(self.height):
            rot_graph += "|"
            for x in range(self.width):
                rot = self.entity_grid[y][x].bend
                if rot == Rotation.CW:
                    rot_graph += "1"
                elif rot == Rotation.CCW:
                    rot_graph += "2"
                else:
                    rot_graph += " "
                rot_graph += "|"
            rot_graph += "\n"
            rot_graph += "-" * (self.width * 2 + 1)
            rot_graph += "\n"

        return dir_graph + "\n" + rot_graph + "\n"

    @staticmethod
    def decode_b64_str(string: str) -> dict:
        leading_version_byte = string[0]
        if leading_version_byte != "0":
            raise RuntimeError("Invalid blueprint string.")
        string = string[1:]
        compressed = base64.b64decode(string)
        raw_bytes = zlib.decompress(compressed)
        return json.loads(raw_bytes)

    @staticmethod
    def decode_bp_book_str(book_str: str) -> list[BalancerBlueprint]:
        data = BalancerBlueprint.decode_b64_str(book_str)
        return BalancerBlueprint.decode_bp_book_dict(data)

    @staticmethod
    def decode_bp_book_dict(book_dict: dict) -> list[BalancerBlueprint]:

        ans = []

        if "blueprint_book" not in book_dict:
            raise RuntimeError(f"invalid blueprint book string. top level keys: {', '.join(book_dict.keys())}")

        bp_dicts = book_dict["blueprint_book"]["blueprints"]

        for bp_dict in bp_dicts:
            if "blueprint" in bp_dict:
                bp = BalancerBlueprint()
                bp.parse_bp_dict(bp_dict["blueprint"])
                ans.append(bp)
                continue
            if "blueprint_book" in bp_dict:
                ans.extend(BalancerBlueprint.decode_bp_book_dict(bp_dict))
                continue
            raise RuntimeError(f"invalid dict for parsing into either blueprint or book. top level keys: {', '.join(bp_dict.keys())}")

        return ans

    @staticmethod
    def decode_blueprint_str(string: str):

        data = BalancerBlueprint.decode_b64_str(string)

        if "blueprint" not in data:
            raise RuntimeError(f"invalid blueprint string. top level keys: {', '.join(data.keys())}")

        data = data["blueprint"]

        # sort entities by number so that list comparison works
        data["entities"].sort(
            key=lambda x: (float(x["position"]["y"]), float(x["position"]["x"]))
        )

        logger.debug(type(data))
        logger.debug(
            json.dumps(
                data,
                sort_keys=True,
                indent=4,
            )
        )
        logger.debug(
            f"Version: {hex(data["version"])} (major: {int(data["version"]) >> major_version_offset_bits})"
        )

        return data

    @staticmethod
    def make_blueprint_book_str(bps: list[BalancerBlueprint]) -> str:
        bp_dicts = [bp.to_bp_dict() for bp in bps]
        ans = {"blueprint_book": {"blueprints": bp_dicts}}
        return BalancerBlueprint.dict_to_bp_str(ans)

    def get_coord_in_direction(
        self, x: int | float, y: int | float, direction: Direction
    ) -> tuple[int | float, int | float]:
        if direction == Direction.UP:
            if y == 0:
                raise ValueError
            return x, y - 1
        if direction == Direction.DOWN:
            if y == self.height - 1:
                raise ValueError
            return x, y + 1
        if direction == Direction.RIGHT:
            if x == self.width - 1:
                raise ValueError
            return x + 1, y
        if direction == Direction.LEFT:
            if x == 0:
                raise ValueError
            return x - 1, y
        raise RuntimeError("Invalid direction")

    def parse_bp_dict(self, blueprint: dict):

        self.version = int(blueprint["version"])

        self.icons = blueprint["icons"]
        self.label = blueprint["label"]

        if "description" in blueprint:
            self.description = blueprint["description"]

        entities = blueprint["entities"]

        self.entity_grid: EntityGrid = []

        if len(entities) == 0:
            self.height = 0
            self.width = 0
            return

        min_x = min_y = sys.maxsize
        max_x = max_y = -sys.maxsize

        bp_entities = [BPEntity(self.version, x) for x in entities]

        for entity in bp_entities:
            min_x = min(min_x, entity.pos_x)
            min_y = min(min_y, entity.pos_y)
            max_x = max(max_x, entity.pos_x)
            max_y = max(max_y, entity.pos_y)

        self.height = round(max_y - min_y + 1)
        self.width = round(max_x - min_x + 1)

        self.min_x = min_x
        self.min_y = min_y

        for _ in range(self.height):
            self.entity_grid.append([])
            for _ in range(self.width):
                self.entity_grid[-1].append(BPEntity())

        for entity in bp_entities:

            entity.pos_x -= min_x
            entity.pos_y -= min_y

            y, x = entity.pos

            self.entity_grid[y][x] = entity

            # account for splitters being 2 tiles, entity is only marked as southeast half
            if entity.is_splitter():

                # make copy of splitter entity at that coord
                splitter_cap_entity = copy.deepcopy(entity)

                if entity.direction.axis == Axis.VERTICAL:
                    self.entity_grid[y][x - 1] = splitter_cap_entity
                    splitter_cap_entity.pos_x = entity.pos_x - 1
                    splitter_cap_entity.pos_y = entity.pos_y
                else:
                    self.entity_grid[y - 1][x] = splitter_cap_entity
                    splitter_cap_entity.pos_x = entity.pos_x
                    splitter_cap_entity.pos_y = entity.pos_y - 1

                # set entities to point to each other
                splitter_cap_entity.splitter_sibling = entity
                entity.splitter_sibling = splitter_cap_entity

                splitter_cap_entity.is_phantom = True

        self.enumerate()

    #  ROFL:ROFL:ROFL:ROFL
    #          _^___
    #  L    __/   [] \
    # LOL===__        \
    #  L      \________]
    #          I   I
    #         --------/

    def to_bp_dict(self) -> dict:
        bp_dict = {
            "entities": [],
            "version": self.version,
            "icons": self.icons,
            "item": "blueprint",
            "label": self.label,
        }

        if self.description:
            bp_dict["description"] = self.description

        for y in range(self.height):
            for x in range(self.width):
                bp_entity = self.entity_grid[y][x]
                if bp_entity.is_real():
                    bp_dict["entities"].append(
                        bp_entity.to_entity_dict(
                            self.version, math.floor(self.min_y), math.floor(self.min_x)
                        )
                    )

        return {"blueprint": bp_dict}

    @staticmethod
    def dict_to_bp_str(d: dict) -> str:
        raw_bytes = json.dumps(d).encode("utf-8")
        logger.debug("Returning bp str:")
        logger.debug(
            json.dumps(
                d,
                sort_keys=True,
                indent=4,
            )
        )
        compressed = zlib.compress(raw_bytes, level=9)
        string = base64.b64encode(compressed).decode("utf-8")
        return "0" + string

    def to_bp_str(self) -> str:
        data = self.to_bp_dict()
        return BalancerBlueprint.dict_to_bp_str(data)

    def write_str_to_file(self, filepath: Path | str):
        if isinstance(filepath, str):
            filepath = Path(filepath)
        if len(filepath.parts) == 1:
            filepath = Path(common.output_folder) / filepath
        with open(filepath.with_suffix(".txt"), "w") as f:
            f.write(self.to_bp_str())

    def entites_as_flat_list(self) -> list[BPEntity]:
        return list(chain.from_iterable(self.entity_grid))

    def prove_regular(self):
        net, _ = self.get_network()

        if not BalancerProofs.partially_input_balanced_proof(net):
            raise RuntimeError(
                "Balancer Blueprint is not even partially input balanced"
            )

        if not BalancerProofs.partially_output_balanced_proof(net):
            raise RuntimeError(
                "Balancer Blueprint is not even partially output balanced"
            )

        if not BalancerProofs.partially_tu_proof(net):
            raise RuntimeError("Balancer Blueprint is not even partially TU")

    def prove_tu(self):
        net, _ = self.get_network()

        if not BalancerProofs.tu_proof(net):
            raise RuntimeError("Balancer Blueprint is not TU")

    def get_network(
        self, optimize: bool = False
    ) -> tuple[BalancerNetwork, dict[BPEntity, Belt | Node]]:

        logger.debug("get_network called")

        for entity in self.entites_as_flat_list():
            if not entity.is_splitter():
                continue
            cap = entity.splitter_sibling
            if cap.empty:
                raise RuntimeError(f"Splitter cap of splitter {entity} is empty")

        if (self.network is not None) and (self.net_mapping is not None):
            logger.debug("returning existing network and mapping")
            return self.network, self.net_mapping

        logger.debug("making new network and mapping")

        self.net_mapping: dict[BPEntity, Belt | Node] = {}

        internal_nodes = {}

        # make nodes for each splitter
        for entity in self.entites_as_flat_list():
            if entity.is_splitter():
                internal_nodes[entity] = Node()
                self.net_mapping[entity] = internal_nodes[entity]
                logger.debug(f"Adding {entity} to internal_nodes")

        io_nodes = []

        self.network = BalancerNetwork()

        # iterate over all splitter entities:
        # for each output x direction:
        #   trace to destination in direction
        #   make belt, if belt not on list
        #   add belt to list

        belts_made = []

        for splitter_entity, node in internal_nodes.items():
            for reverse in [True, False]:
                for use_head in [True, False]:
                    # use_head: True when using true splitter entity, false when using splitter cap (nearly empty entity next to it)
                    start_entity = (
                        splitter_entity
                        if use_head
                        else splitter_entity.splitter_sibling
                    )
                    curr_entity = start_entity
                    logger.debug(
                        f"Seeking from {splitter_entity} ({reverse=}, {use_head=}) (start_entity={start_entity})"
                    )
                    other_node = None
                    other_node_splitter_cap = False
                    belts_visited = []
                    while True:

                        last_entity = curr_entity

                        curr_entity = self.find_connected_entity(curr_entity, reverse)

                        if curr_entity.is_splitter_cap():
                            curr_entity = curr_entity.splitter_sibling
                            other_node_splitter_cap = True

                        if curr_entity.empty:
                            if last_entity.is_belt() or last_entity.is_underground():
                                # empty entity, found I/O belt
                                other_node = Node()
                                io_nodes.append(other_node)
                                self.net_mapping[last_entity] = other_node
                                belts_visited.remove(last_entity)
                                logger.debug(
                                    f"net_mapping[{last_entity}] = {other_node}"
                                )
                                connector_str = " <- " if reverse else " -> "
                                logger.debug(
                                    str(splitter_entity)
                                    + connector_str
                                    + f"I/O node @ ({last_entity.pos})"
                                )
                            else:
                                # splitter with nothing connecting to it is not an I/O
                                pass
                            break
                        elif curr_entity.is_splitter():
                            # found dest node
                            other_node = internal_nodes[curr_entity]
                            connector_str = " <- " if reverse else " -> "
                            logger.debug(
                                str(splitter_entity) + connector_str + str(curr_entity)
                            )
                            break
                        elif (
                            not curr_entity.is_underground()
                            and not curr_entity.is_belt()
                        ):
                            raise RuntimeError(
                                "Belt in balancer faces an entity that is not a splitter, belt, or underground."
                            )
                        else:
                            # visited belt/underground, track it
                            belts_visited.append(curr_entity)

                        logger.debug(f"\t{curr_entity}")

                    if other_node is None:
                        # no belt to be made
                        continue

                    # check priority of source and dest splitter

                    # remember if the belt connects to the other entity at a splitter cap,
                    # and use that to fetch its relevant priority
                    curr_entity_connect = (
                        curr_entity.splitter_sibling
                        if other_node_splitter_cap
                        else curr_entity
                    )
                    logger.debug(f"\t{curr_entity_connect=}")

                    if reverse:
                        source_priority = curr_entity_connect.has_priority(
                            IOType.OUTPUT
                        )
                        dest_priority = start_entity.has_priority(IOType.INPUT)
                    else:
                        source_priority = start_entity.has_priority(IOType.OUTPUT)
                        dest_priority = curr_entity_connect.has_priority(IOType.INPUT)

                    logger.debug(f"\t{source_priority=}, {dest_priority=}")

                    # get "key" for belt to avoid duplicating internal belts
                    if not curr_entity_connect.empty:
                        # other_node is from a splitter, so we need to check if we already connected these two positions
                        # this checks the positions, not the splitter head entity,
                        # so two belts between the same two splitters will still both be added this way
                        if reverse:
                            # seeking backwards, so starting node was actually dest
                            belt_key = (
                                curr_entity_connect.pos_x,
                                curr_entity_connect.pos_y,
                                start_entity.pos_x,
                                start_entity.pos_y,
                            )
                        else:
                            belt_key = (
                                start_entity.pos_x,
                                start_entity.pos_y,
                                curr_entity_connect.pos_x,
                                curr_entity_connect.pos_y,
                            )

                        logger.debug(f"Checking {belt_key}")

                        if belt_key in belts_made:
                            logger.debug("Belt already made")
                            continue

                        belts_made.append(belt_key)

                    # make belt
                    if reverse:
                        # seeking backwards, so starting node was actually dest
                        belt = Belt(other_node, node, source_priority, dest_priority)
                    else:
                        belt = Belt(node, other_node, source_priority, dest_priority)

                    logger.debug(f"New belt: {belt}")

                    self.network.belts.append(belt)

                    for visited_entity in belts_visited:
                        self.net_mapping[visited_entity] = belt
                        logger.debug(f"net_mapping[{visited_entity}] = {belt}")

        if len(internal_nodes.keys()) == 0:
            # no splitters
            # TODO make actual mapping of nets using belts in BP
            # for now, just assume its a 1x1
            logger.debug("No internal nodes found")
            self.network = BalancerNetwork_Book.make_NxN(1)
            self.net_mapping = {}

        self.network.postprocess_nodes(optimize)
        return self.network, self.net_mapping

    def find_connected_entity(
        self, from_entity: BPEntity, reverse: bool = False
    ) -> BPEntity:
        logger.debug(
            f"find_connected_entity called (from_entity={str(from_entity)}, {reverse=})"
        )
        y, x = from_entity.pos
        if from_entity.is_underground() and (
            (from_entity.type == IOType.OUTPUT and reverse)
            or (from_entity.type == IOType.INPUT and not reverse)
        ):
            # find the location of the corresponding underground
            candidate_x = x
            candidate_y = y
            x1 = y1 = None
            dist_from_start = 0
            while True:
                try:
                    dir_to_try = (
                        from_entity.direction.reverse
                        if reverse
                        else from_entity.direction
                    )
                    candidate_x, candidate_y = self.get_coord_in_direction(
                        candidate_x, candidate_y, dir_to_try
                    )
                    dist_from_start += 1
                    if dist_from_start > from_entity.get_underground_len() + 1:
                        raise ValueError
                except ValueError:
                    # out of bounds (or out of range), no partner
                    raise RuntimeError(
                        f"Underground in balancer ({str(from_entity)}) has no corresponding underground"
                    )

                candidate_entity = self.entity_grid[candidate_y][candidate_x]

                if not candidate_entity.is_underground():
                    continue
                if candidate_entity.direction.is_perpendicular(from_entity.direction):
                    continue

                if candidate_entity.direction.reverse == from_entity.direction:
                    raise RuntimeError(
                        f"Underground in balancer ({str(from_entity)}) has broken link--sees underground flowing in opposite direction"
                    )

                if candidate_entity.opening_dir() == from_entity.opening_dir():
                    raise RuntimeError(
                        f"Underground in balancer ({str(from_entity)}) has broken link--sees underground opening in the same direction"
                    )

                # found corresponding underground. exit
                x1 = candidate_x
                y1 = candidate_y
                break
        elif reverse:
            # not looking for an underground pair, just look for things pointing here
            dirs_to_try = [
                from_entity.direction.reverse,
                from_entity.direction.turn(Rotation.CW),
                from_entity.direction.turn(Rotation.CCW),
            ]

            if (
                from_entity.is_underground()
                or from_entity.is_splitter()
                or from_entity.is_splitter_cap()
            ):
                # underground entrance or splitter, only relevant direction is backwards
                dirs_to_try = [from_entity.direction.reverse]

            entities_pointing_here = []
            debug_str = f"\t({x}, {y}) <- "
            for dir_to_try in dirs_to_try:
                try:
                    x1, y1 = self.get_coord_in_direction(x, y, dir_to_try)
                except ValueError:
                    # out of bounds, nothing here
                    continue

                candidate_entity = self.entity_grid[y1][x1]

                if candidate_entity.empty:
                    continue

                if candidate_entity.direction == dir_to_try.reverse and not (
                    candidate_entity.is_underground()
                    and candidate_entity.type == IOType.INPUT
                ):
                    # this entity is pointing to from_entity (excluding undergrounds closing to this direction)
                    debug_str += f"({x1}, {y1})"
                    entities_pointing_here.append(candidate_entity)

            if len(entities_pointing_here) == 0:
                # nothing pointing here, return empty entity
                logger.debug("(None)")
                return BPEntity()

            if len(entities_pointing_here) == 1:
                # unambiguous
                logger.debug(debug_str)
                return entities_pointing_here[0]

            eph_str = "; ".join([str(x) for x in entities_pointing_here])

            # more than one entity points here, meaning lane shenanigans will be happening
            raise RuntimeError(
                f"Lane balancing techniques are being used for this balancer, "
                f"which is currently unsupported. "
                f"{eph_str}"
            )

        else:
            # not looking for an underground pair, just find next belt
            try:
                x1, y1 = self.get_coord_in_direction(x, y, from_entity.direction)
            except ValueError:
                # out of bounds, return empty entity
                return BPEntity()

        logger.debug(f"\t({x}, {y}) -> ({x1}, {y1})")

        candidate_entity = self.entity_grid[y1][x1]

        if (
            candidate_entity.is_splitter() or candidate_entity.is_splitter_cap()
        ) and candidate_entity.direction != from_entity.direction:
            if from_entity.is_underground() or from_entity.is_belt():
                raise RuntimeError(
                    f"{str(from_entity)} points to the side of a splitter at {str(candidate_entity)}"
                )

            # else, assumed to be splitter. return empty entity, which will be interpreted as "connects to nothing"
            return BPEntity()

        return candidate_entity

    def enumerate(self):

        # call after populating an entity grid

        # makes splitter caps
        # ensures unique entity instances
        # ensures unique entity numbers
        # recalculates height and width
        # sets version of self
        # ensures splitter siblings are linked
        # calculates orientation of balancer
        # sets "bend" of belt entities to ensure correct rendering

        self.network = None
        self.net_mapping = None
        self.orientation = None

        # make splitter siblings
        for y in range(len(self.entity_grid)):
            for x in range(len(self.entity_grid[0])):

                entity: BPEntity = self.entity_grid[y][x]

                if not entity.is_splitter():
                    continue

                ss_x = x
                ss_y = y

                if entity.direction.axis == Axis.VERTICAL:
                    ss_x -= 1
                else:
                    ss_y -= 1

                if ss_x < 0 or ss_y < 0:
                    raise RuntimeError(
                        f"entity {entity} (hasnt been enumerated yet, its actually at ({x=}, {y=})) can't have splitter sibling since it would be out of bounds"
                    )

                ss_entity = copy.deepcopy(entity)

                ss_entity.is_phantom = True

                self.entity_grid[ss_y][ss_x] = ss_entity

                logger.debug(f"\tLinked {entity} and {ss_entity}")

        max_x = max_y = 0

        e_num = 1
        entity_ids_seen = []
        for y in range(len(self.entity_grid)):
            for x in range(len(self.entity_grid[0])):

                entity: BPEntity = self.entity_grid[y][x]

                old_id = id(entity)

                if id(entity) in entity_ids_seen:
                    entity = copy.deepcopy(entity)
                    self.entity_grid[y][x] = entity
                entity_ids_seen.append(id(entity))

                new_id = id(entity)

                # assign positions to all entities
                entity.pos_x = x
                entity.pos_y = y

                if entity.empty:
                    # skip min/max X calcs and enumeration for empty entities
                    continue

                max_x = max(max_x, entity.pos_x)
                max_y = max(max_y, entity.pos_y)

                logger.debug(f"\t{entity} ({hex(old_id)[3:]}) -> ({hex(new_id)[3:]})")

                if entity.is_phantom:
                    # skip enumeration for splitter phantoms
                    continue

                entity.entity_number = e_num
                e_num += 1

        # reestablish splitter sibling links
        for y in range(len(self.entity_grid)):
            for x in range(len(self.entity_grid[0])):

                entity: BPEntity = self.entity_grid[y][x]

                if not entity.is_splitter():
                    continue

                ss_x = entity.pos_x
                ss_y = entity.pos_y

                if entity.direction.axis == Axis.VERTICAL:
                    ss_x -= 1
                else:
                    ss_y -= 1

                ss_entity: BPEntity = self.entity_grid[ss_y][ss_x]

                entity.splitter_sibling = ss_entity
                ss_entity.splitter_sibling = entity

                logger.debug(f"\tRe-linked {entity} and {ss_entity}")

        self.width = max_x + 1
        self.height = max_y + 1

        # seek belts that can orient us (belts outputting to an edge)
        # also detect max belt level
        for y in range(len(self.entity_grid)):
            for x in range(len(self.entity_grid[0])):

                entity: BPEntity = self.entity_grid[y][x]

                if entity.empty:
                    continue

                if self.orientation is None and entity.is_output(
                    self.width, self.height
                ):
                    self.orientation = entity.direction

                bl = entity.level
                if self.beltlevel is None or bl > self.beltlevel:
                    self.beltlevel = bl

        # find belts that should bend when rendered
        for y in range(self.height):
            for x in range(self.width):

                entity = self.entity_grid[y][x]

                if entity.empty:
                    continue

                if not entity.is_belt():
                    continue

                # set default
                entity.bend = Rotation.NONE

                b_dir = entity.direction

                connected_from_behind = False
                try:
                    x1, y1 = self.get_coord_in_direction(x, y, b_dir.reverse)
                    candidate_entity = self.entity_grid[y1][x1]
                    if candidate_entity.is_underground():
                        if candidate_entity.opening_dir() != b_dir:
                            # closed end, ignore
                            raise ValueError
                    connected_from_behind = (
                        not candidate_entity.empty
                    ) and candidate_entity.direction == b_dir
                except ValueError:
                    pass
                except AttributeError:
                    pass

                if connected_from_behind:
                    # will never be bent
                    continue

                dir_cw = b_dir.turn(Rotation.CW)
                dir_ccw = b_dir.turn(Rotation.CCW)

                connected_from_left = False
                try:
                    x1, y1 = self.get_coord_in_direction(x, y, dir_ccw)
                    candidate_entity = self.entity_grid[y1][x1]
                    if candidate_entity.is_underground():
                        if candidate_entity.opening_dir() != dir_cw:
                            # closed end, ignore
                            raise ValueError
                    connected_from_left = (
                        not candidate_entity.empty
                    ) and candidate_entity.direction == dir_cw
                except ValueError:
                    pass
                except AttributeError:
                    pass

                connected_from_right = False
                try:
                    x1, y1 = self.get_coord_in_direction(x, y, dir_cw)
                    candidate_entity = self.entity_grid[y1][x1]
                    if candidate_entity.is_underground():
                        if candidate_entity.opening_dir() != dir_ccw:
                            # closed end, ignore
                            raise ValueError
                    connected_from_right = (
                        not candidate_entity.empty
                    ) and candidate_entity.direction == dir_ccw
                except ValueError:
                    pass
                except AttributeError:
                    pass

                if connected_from_left == connected_from_right:
                    # if both or neither, no bend
                    continue

                if connected_from_left:
                    # implies not connected from right so the input of the belt bends left (so it bends clockwise)
                    entity.bend = Rotation.CCW
                else:
                    # implies not connected from left so the input of the belt bends right (so it bends counterclockwise)
                    entity.bend = Rotation.CW

    def reverse(self) -> BalancerBlueprint:
        # reverses the flow of all elements
        # dont need to swap splitter siblings, ordering is based on axis which wont be changing

        # WARNING: this function will often break balancers, since belts behave differently around things facing towards them vs away.
        # For example, multiple splitters facing away from a belt is OK, but those same splitters now facing that belt will try to feed it,
        # resulting in an error.
        # only call this if you know what youre doing.

        for y in range(self.height):
            for x in range(self.width):

                entity = self.entity_grid[y][x]

                new_direction = entity.direction.reverse
                new_direction = new_direction.turn(entity.bend.reverse)
                entity.direction = new_direction

                entity.type = entity.type.reverse

                old_in_pri = entity.input_priority
                entity.input_priority = entity.output_priority.reverse
                entity.output_priority = old_in_pri.reverse

                # i could do some intelligent sleuthing and determine if i think this splitter NEEDs a blocking filter in the side underground case,
                # but right now i have no need for that feature.
                # What i do need is to remove this property so it doesnt end up aplying to input priorities that have been commuted to the output.
                entity.filter = False

        if common.debug:
            BluePrintRenderer.renderBpToFile(self, "bp_reverse_pre_enum")

        self.enumerate()
        return self

    def flip(self, axis: Axis) -> BalancerBlueprint:
        new_entity_grid: EntityGrid = []

        for y in range(self.height):
            new_entity_grid.append([BPEntity() for _ in range(self.width)])

        for y in range(self.height):
            for x in range(self.width):

                entity = self.entity_grid[y][x]

                new_y = self.height - y - 1 if axis == Axis.VERTICAL else y
                new_x = self.width - x - 1 if axis == Axis.HORIZONTAL else x

                # account for spliiters and caps: if their spatial order is being reversed in all this,
                # we need to flip it back again
                if entity.is_splitter():
                    offset = 1
                elif entity.is_splitter_cap():
                    offset = -1
                else:
                    offset = 0

                if axis == Axis.VERTICAL and entity.direction.axis == Axis.HORIZONTAL:
                    new_y += offset
                elif axis == Axis.HORIZONTAL and entity.direction.axis == Axis.VERTICAL:
                    new_x += offset

                entity.bend = entity.bend.reverse
                entity.direction = entity.direction.flip(axis)

                entity.output_priority = entity.output_priority.reverse
                entity.input_priority = entity.input_priority.reverse

                new_entity_grid[new_y][new_x] = entity

        self.entity_grid = new_entity_grid
        self.enumerate()

        return self

    def rotate(self, rot: Rotation):

        new_entity_grid = []

        for y in range(self.width):
            new_entity_grid.append([])
            for x in range(self.height):
                new_entity_grid[-1].append(BPEntity())

        for y in range(self.height):
            for x in range(self.width):
                entity = self.entity_grid[y][x]
                if not entity.is_splitter():
                    continue
                # swap splitter heads with phantoms, in specific situations
                if (
                    rot == Rotation.CW and entity.direction.axis == Axis.HORIZONTAL
                ) or (rot == Rotation.CCW and entity.direction.axis == Axis.VERTICAL):
                    ss_y, ss_x = entity.splitter_sibling.pos
                    self.entity_grid[ss_y][ss_x] = entity
                    self.entity_grid[y][x] = entity.splitter_sibling
                    logger.debug(
                        f"Swapped splitter head/phantom: "
                        f"Head is {self.entity_grid[ss_y][ss_x]} now @ {ss_x}, {ss_y}; "
                        f"Phantom is {self.entity_grid[y][x]} now @ {x}, {y}"
                    )

        for y in range(self.height):
            for x in range(self.width):
                entity = self.entity_grid[y][x]
                if entity.empty:
                    continue
                # rotate all entities in place
                entity.direction = entity.direction.turn(rot)

        for y in range(self.height):
            for x in range(self.width):

                entity = self.entity_grid[y][x]
                if entity.empty:
                    continue

                if rot == Rotation.CCW:
                    new_entity_grid[self.width - x - 1][y] = entity
                else:
                    new_entity_grid[x][self.height - y - 1] = entity

        self.entity_grid = new_entity_grid
        self.enumerate()

    def rotate_to(self, direction: Direction):

        if self.orientation is None:
            raise RuntimeError(
                "Can't rotate this blueprint to an absolute orientation "
                "because it has no known orientation to begin with. "
                "Orientation is obtained by finding belts pointing to an edge."
            )

        test_dir = self.orientation
        num_cw_turns = 0
        while test_dir != direction:
            test_dir = test_dir.turn(Rotation.CW)
            num_cw_turns += 1

        test_dir = self.orientation
        num_ccw_turns = 0
        while test_dir != direction:
            test_dir = test_dir.turn(Rotation.CCW)
            num_ccw_turns += 1

        if num_cw_turns < num_ccw_turns:
            for _ in range(num_cw_turns):
                self.rotate(Rotation.CW)
        else:
            for _ in range(num_ccw_turns):
                self.rotate(Rotation.CCW)

    def loopback_ios(self, num_ios: int):

        assert num_ios >= 0

        if num_ios == 0:
            return

        if num_ios > 1:
            for i in range(num_ios):
                self.loopback_ios(1)
            return

        self.rotate_to(Direction.RIGHT)

        # 1. ensure there is space on the bottom side for a loopback

        #   a. check if all tiles on bottom row are empty
        bot_row_empty = True
        for x in range(self.width):
            if not self.entity_grid[self.height - 1][x].empty:
                bot_row_empty = False
                break

        #   b. if not, add a row at the bottom
        if not bot_row_empty:
            self.entity_grid.append([])
            for x in range(self.width):
                self.entity_grid[-1].append(BPEntity())

            # need to place a belt in this new row so that future calls to enumerate wont ignore it and cut the height down
            self.height += 1

            dummy_belt = None
            for y in range(self.height):
                for x in range(self.width):
                    entity = self.entity_grid[y][x]
                    if entity.is_belt():
                        dummy_belt = entity
                        break
            self.entity_grid[self.height - 1][self.width // 2] = dummy_belt

            # no need to fully enumerate, save a bit of time

        # 2. find bottommost input
        bot_inp_y = None
        for y in range(self.height - 1, -1, -1):
            # bottom to top
            entity = self.entity_grid[y][0]
            if entity.is_input(self.width, self.height):
                bot_inp_y = y
                break

        # 3. ensure there is space below the input for a loopback

        #   a. check if all tiles on input column below the input are empty
        below_input_empty = True
        for y in range(bot_inp_y + 1, self.height):
            if not self.entity_grid[y][0].empty:
                below_input_empty = False
                break

        #   b. if not, add a new column before the input, and extend all inputs to the new column
        if not below_input_empty:
            for y in range(self.height):
                input_was_here = self.entity_grid[y][0].is_input(
                    self.width, self.height
                )
                self.entity_grid[y].insert(0, BPEntity())
                if input_was_here:
                    self.entity_grid[y][0] = self.entity_grid[y][1]

            self.enumerate()

        # 4. find bottommost output
        bot_out_x = self.width - 1
        bot_out_y = None
        for y in range(self.height - 1, -1, -1):
            # bottom to top
            logger.info(f"checking entity at ({self.width - 1}, {y})")
            entity = self.entity_grid[y][self.width - 1]
            if entity.is_output(self.width, self.height):
                bot_out_y = y
                break

        # 5. ensure there is space below the output for a loopback

        #   a. check if all tiles on output column below the output are empty
        below_output_empty = True
        for y in range(bot_out_y + 1, self.height):
            if not self.entity_grid[y][self.width - 1].empty:
                below_output_empty = False
                break

        #   b. if not, add a new column after the output, and extend all outputs to the new column (update bottommost output ref)
        if not below_output_empty:
            for y in range(self.height):
                output_was_here = self.entity_grid[y][self.width - 1].is_output(
                    self.width, self.height
                )
                self.entity_grid[y].append(BPEntity())
                if output_was_here:
                    self.entity_grid[y][-1] = self.entity_grid[y][self.width - 1]

            self.enumerate()
            bot_out_x += 1

        # 6. turn output from 4. south
        bot_out = self.entity_grid[bot_out_y][bot_out_x]
        bot_out.direction = Direction.DOWN

        # 7. add belts to complete loopback path

        #   a. south to (one before) bottom
        for y in range(bot_out_y + 1, self.height - 1):
            self.entity_grid[y][self.width - 1] = bot_out

        #   b. west to (one before) input column
        reverse_belt = copy.deepcopy(bot_out)
        reverse_belt.direction = Direction.LEFT

        for x in range(1, self.width):
            self.entity_grid[self.height - 1][x] = reverse_belt

        up_belt = copy.deepcopy(bot_out)
        up_belt.direction = Direction.UP

        #   c. up to (one before) input
        for y in range(bot_inp_y + 1, self.height):
            self.entity_grid[y][0] = up_belt

        # 8. enumerate
        self.enumerate()

    def trim_to_network(
        self,
        net: Optional[BalancerNetwork] = None,
        net_map: Optional[dict[BPEntity, Belt | Node]] = None,
    ):

        self_net, self_net_map = self.get_network()

        if net is None:
            net = self_net

        if net_map is None:
            net_map = self_net_map

        for entity in self.entites_as_flat_list():

            if entity.empty:
                continue

            logger.debug(f"trim_to_network: checking {entity}")

            if entity.is_splitter_cap():
                # need not deal with these
                continue

            if entity not in net_map.keys():
                logger.debug("\tremoved.")
                entity.empty = True

                if entity.is_splitter():
                    # cover splitter caps when removing splitter heads
                    entity.splitter_sibling.empty = True

                continue

            net_obj = net_map[entity]
            if not (net_obj in net.nodes or net_obj in net.belts):
                logger.debug("\tremoved.")
                entity.empty = True

    def downgrade(self):

        try:
            logger.debug("fetching network before downgrade")
            self.get_network()
        except RuntimeError as e:
            raise RuntimeError(f"This blueprint has network errors and cannot be downgraded. Error: {str(e)}")

        self.network = None
        self.net_mapping = None

        for entity in self.entites_as_flat_list():
            entity.downgrade()

        try:
            self.get_network()
        except RuntimeError as e:
            raise RuntimeError(f"This blueprint cannot be downgraded given how far apart some undergrounds are. Error: {str(e)}")

    def upgrade(self):
        for entity in self.entites_as_flat_list():
            entity.upgrade()

    def convert_level_to(self, level: BeltLevel):
        for entity in self.entites_as_flat_list():
            entity.convert_level_to(level)
