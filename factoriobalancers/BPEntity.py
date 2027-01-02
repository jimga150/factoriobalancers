import enum
import math
from typing import Optional

from factoriobalancers import common

logger = common.setup_logger(__name__)


major_version_offset_bits = 6 * 8


class Rotation(enum.Enum):
    NONE = -1
    CW = 0
    CCW = 1

    @property
    def reverse(self) -> Rotation:
        if self == Rotation.NONE:
            return self
        return Rotation.CW if self == Rotation.CCW else Rotation.CCW


class Axis(enum.Enum):
    VERTICAL = 0,
    HORIZONTAL = 1


class Direction(enum.Enum):
    NONE = -1
    UP = 0
    RIGHT = 1
    DOWN = 2
    LEFT = 3

    @property
    def reverse(self) -> Direction:
        if self == Direction.NONE:
            return self
        if self == Direction.UP:
            return Direction.DOWN
        elif self == Direction.DOWN:
            return Direction.UP
        elif self == Direction.RIGHT:
            return Direction.LEFT
        elif self == Direction.LEFT:
            return Direction.RIGHT
        raise RuntimeError(f"Invalid direction: {self}")

    def turn(self, rot: Rotation) -> Direction:
        if rot == Rotation.NONE:
            return self
        if self == Direction.UP:
            return Direction.RIGHT if rot == Rotation.CW else Direction.LEFT
        elif self == Direction.DOWN:
            return Direction.LEFT if rot == Rotation.CW else Direction.RIGHT
        elif self == Direction.RIGHT:
            return Direction.DOWN if rot == Rotation.CW else Direction.UP
        elif self == Direction.LEFT:
            return Direction.UP if rot == Rotation.CW else Direction.DOWN
        raise RuntimeError(f"Invalid direction: {self}")

    def flip(self, axis: Axis) -> Direction:
        if axis == self.axis:
            return self.reverse
        return self

    @property
    def axis(self) -> Axis:
        return (
            Axis.VERTICAL if self in [Direction.UP, Direction.DOWN] else Axis.HORIZONTAL
        )

    def is_perpendicular(self, other: Direction) -> bool:
        return self.axis != other.axis

    def to_int(self, version: int) -> int:
        mul = 2 if version >> major_version_offset_bits == 1 else 4
        return int(self.value) * mul


class IOType(enum.Enum):
    NONE = -1
    INPUT = 0
    OUTPUT = 1

    @staticmethod
    def from_type(bp_str: str):
        if bp_str == "input":
            return IOType.INPUT
        elif bp_str == "output":
            return IOType.OUTPUT
        return IOType.NONE

    def __str__(self):
        if self == IOType.INPUT:
            return "input"
        if self == IOType.OUTPUT:
            return "output"
        return "none"

    @property
    def reverse(self) -> IOType:
        if self == IOType.NONE:
            return self
        if self == IOType.INPUT:
            return IOType.OUTPUT
        if self == IOType.OUTPUT:
            return IOType.INPUT
        raise RuntimeError(f"Invalid IO type: {self}")


class Priority(enum.Enum):
    NONE = -1
    LEFT = 0
    RIGHT = 1

    @staticmethod
    def from_str(arg: str):
        if arg == "left":
            return Priority.LEFT
        elif arg == "right":
            return Priority.RIGHT
        return Priority.NONE

    def __str__(self):
        if self == Priority.LEFT:
            return "left"
        if self == Priority.RIGHT:
            return "right"
        return "none"

    def __eq__(self, other):
        if isinstance(other, Priority):
            return super().__eq__(other)
        if isinstance(other, Direction):
            if other == Direction.LEFT:
                return self == Priority.LEFT
            elif other == Direction.RIGHT:
                return self == Priority.RIGHT
            elif other == Direction.NONE:
                return self == Priority.NONE
            else:
                return False
        return False

    def __ne__(self, other):
        return not (self == other)

    def __hash__(self):
        return self.value

    @property
    def reverse(self) -> Priority:
        if self == Priority.NONE:
            return self
        if self == Priority.LEFT:
            return Priority.RIGHT
        elif self == Priority.RIGHT:
            return Priority.LEFT


class BeltLevel:
    def __init__(self, name: str, underground_length: int):
        self.name = name
        self.underground_length = underground_length

    def __gt__(self, other):
        return self.underground_length > other.underground_length

    def __lt__(self, other):
        return self.underground_length < other.underground_length

    def __eq__(self, other):
        return self.underground_length == other.underground_length

    def __ne__(self, other):
        return not (self == other)

    def prefix(self) -> str:
        if self.name == "normal":
            return ""
        return self.name + "-"


BLBelt = BeltLevel("normal", 4)
BLFast = BeltLevel("fast", 6)
BLExpress = BeltLevel("express", 8)
BLTurbo = BeltLevel("turbo", 10)

belt_levels = [BLBelt, BLFast, BLExpress, BLTurbo]


class BPEntity:
    entity_keys_to_ensure = {
        "direction": 0,
    }

    NAME_SPLITTER = "splitter"
    NAME_BELT = "transport-belt"
    NAME_UNDERGROUND = "underground-belt"

    default_version = 2 << major_version_offset_bits

    def __init__(self, version: int = default_version, entity: Optional[dict] = None):

        self.empty = entity is None

        # set to BPEntity of splitter on other tile when this is part of a pair
        self.splitter_sibling = None

        self.direction = Direction.NONE

        if self._empty:
            # dont bother setting other attributes
            return

        # True when this is not a real entity, only the shadow of another.
        # used for spacial reasoning, but not rendering
        self.is_phantom = False

        for k, dv in self.entity_keys_to_ensure.items():
            try:
                _ = entity[k]
            except KeyError:
                entity[k] = dv

        self.name = entity["name"]

        self.level = BLBelt
        for level in belt_levels:
            if level.name in self.name:
                self.level = level

        self.entity_number = entity["entity_number"]

        divisor = 2 if version >> major_version_offset_bits == 1 else 4
        self.direction = Direction(int(entity["direction"]) / divisor)

        try:
            self.type = IOType.from_type(entity["type"])
        except KeyError:
            self.type = IOType.NONE

        try:
            self.output_priority = Priority.from_str(entity["output_priority"])
        except KeyError:
            self.output_priority = Priority.NONE

        if self.output_priority != Priority.NONE:
            # for now this is just a boolean, assuming that any filter splitter
            # is just sending deconstruction planners to the filtered output so it doesnt go into the side of an underground.
            self.filter = "filter" in entity
        else:
            self.filter = False

        try:
            self.input_priority = Priority.from_str(entity["input_priority"])
        except KeyError:
            self.input_priority = Priority.NONE

        # for most entities, these coordinates point to the middle of a square.
        # for the top left (single tile) entity, this would be (0.5, 0.5)
        # splitters are positioned in the center of the tile coordinate pointing parallel to their facing direction,
        # and on the line passing through their middle, for the coordinate perpendicular to them.
        # i.e. a splitter facing north may be positioned at x=2, y=1.5
        # here we round them all down.
        # this makes the happy coincidence where the splitter "head" entity
        # (the entity that gets represented for the splitter)
        # which is always in the greater perpendicular coordinate
        # is also positioned this way in the new integer system
        # this is corrected on export
        self.pos_x = math.floor(float(entity["position"]["x"]))
        self.pos_y = math.floor(float(entity["position"]["y"]))

        # to be filled in later
        self.bend = Rotation.NONE

    def __str__(self):
        if self.empty:
            return "[empty entity]"
        return f"#{self.entity_number}; {self.name} @ (x={self.pos_x}, y={self.pos_y}) facing {self.direction}"

    def __eq__(self, other):
        return self.entity_number == other.entity_number

    def __ne__(self, other):
        return not (self == other)

    def __hash__(self):
        return hash(self.entity_number)

    @property
    def pos(self) -> tuple[int, int]:
        return self.pos_y, self.pos_x

    def downgrade(self):
        curr_level_index = belt_levels.index(self.level)
        if curr_level_index == 0:
            raise ValueError(f"{self} is already at the lowest level")
        self.convert_level_to(belt_levels[curr_level_index - 1])

    def upgrade(self):
        curr_level_index = belt_levels.index(self.level)
        if curr_level_index == len(belt_levels) - 1:
            raise ValueError(f"{self} is already at the highest level")
        self.convert_level_to(belt_levels[curr_level_index + 1])

    def convert_level_to(self, level: BeltLevel):
        if not self.is_real():
            return

        if self.level == level:
            return

        logger.debug(f"Converting {self.name} to level {level.name}")

        if level > BLBelt and self.level > BLBelt:
            self.name = self.name.replace(self.level.name, level.name)
        elif level > BLBelt and self.level == BLBelt:
            self.name = level.prefix() + self.name
        elif level == BLBelt and self.level > BLBelt:
            self.name = self.name.replace(self.level.prefix(), "")
        else:
            raise RuntimeError(f"Invalid level conversion from {self.level.name} to {level.name}")

        self.level = level

    def to_entity_dict(
        self, version: int, y_offset: int = 0, x_offset: int = 0
    ) -> dict:

        if not self.is_real():
            raise ValueError("This BPEntity is not real")

        ans = {"name": self.name, "direction": self.direction.to_int(version)}

        if self.type != IOType.NONE:
            ans["type"] = str(self.type)

        # most entities define "center" as the center of the single tile
        x_center = self.pos_x + x_offset + 0.5
        y_center = self.pos_y + y_offset + 0.5

        # splitters place the center on the line between the halves
        if self.is_splitter():
            if self.direction.axis == Axis.VERTICAL:
                x_center -= 0.5
            else:
                y_center -= 0.5

        if x_center.is_integer():
            x_center = int(x_center)

        if y_center.is_integer():
            y_center = int(y_center)

        ans["position"] = {"x": x_center, "y": y_center}

        ans["entity_number"] = self.entity_number

        ans["output_priority"] = str(self.output_priority)
        ans["input_priority"] = str(self.input_priority)

        if self.filter:
            ans["filter"] = {
                "comparator": "=",
                "name": "deconstruction-planner",
                "quality": "normal"
            }

        return ans

    @property
    def empty(self) -> bool:
        return self._empty

    @empty.setter
    def empty(self, arg: bool):
        self._empty = arg

        if not self._empty:
            return

        self.splitter_sibling = None
        self.direction = Direction.NONE
        self.is_phantom = False
        self.type = IOType.NONE
        self.output_priority = Priority.NONE
        self.input_priority = Priority.NONE
        self.bend = Rotation.NONE
        self.filter = False

    @empty.deleter
    def empty(self):
        del self._empty

    def is_belt(self) -> bool:
        if self.empty:
            return False
        return BPEntity.NAME_BELT in self.name

    def is_splitter(self) -> bool:
        if self.empty or self.is_phantom:
            return False
        return BPEntity.NAME_SPLITTER in self.name

    def is_splitter_cap(self) -> bool:
        if self.empty:
            return False
        return self.is_phantom

    def is_underground(self) -> bool:
        if self.empty:
            return False
        return BPEntity.NAME_UNDERGROUND in self.name

    def opening_dir(self) -> Direction:
        if self.empty:
            raise ValueError("This BPEntity is empty")
        if not self.is_underground():
            raise ValueError("This BPEntity is not an underground")
        return self.direction if self.type == IOType.OUTPUT else self.direction.reverse

    def get_underground_len(self) -> int:

        if self.empty:
            raise ValueError("This BPEntity is empty")

        return self.level.underground_length

    def prefix(self) -> str:
        return self.level.prefix()

    def is_real(self):
        return (not self.empty) and (not self.is_phantom)

    # get side of splitter this BPEntity represents, from the splitters perspective
    def get_splitter_side(self) -> Direction:
        # splitter entity is always at the higher coordinate in the dim it spans
        # so an up or down facing one has the entity at the higher X
        # and a left or right facing one has the higher Y
        if self.empty:
            raise ValueError("This BPEntity is empty")
        if self.direction in [Direction.UP, Direction.RIGHT]:
            return Direction.LEFT if self.is_phantom else Direction.RIGHT
        else:
            return Direction.RIGHT if self.is_phantom else Direction.LEFT

    # return True if this side (pointed to by this BPEntity) of this splitter has priority on the port (input or output)
    def has_priority(self, port: IOType) -> bool:
        if self.empty:
            return False

        splitter_side = self.get_splitter_side()

        logger.debug("has_priority called")
        logger.debug(f"splitter_side: {splitter_side}")
        logger.debug(f"port: {port}")
        logger.debug(f"output_priority: {self.output_priority}")
        logger.debug(f"input_priority: {self.input_priority}")

        if port == IOType.OUTPUT:
            return self.output_priority == splitter_side
        if port == IOType.INPUT:
            return self.input_priority == splitter_side
        return False

    def is_input(self, width: int, height: int) -> bool:

        if not (self.is_belt() or self.is_underground()):
            return False

        input_dir = self.direction.reverse
        input_dir = input_dir.turn(self.bend.reverse)

        return self.faces_edge(input_dir, width, height)

    def is_output(self, width: int, height: int) -> bool:

        if not (self.is_belt() or self.is_underground()):
            return False

        return self.faces_edge(self.direction, width, height)

    def faces_edge(self, direction: Direction, width: int, height: int):

        if direction == Direction.LEFT:
            return self.pos_x == 0

        if direction == Direction.RIGHT:
            return self.pos_x == width - 1

        if direction == Direction.UP:
            return self.pos_y == 0

        if direction == Direction.DOWN:
            return self.pos_y == height - 1

        raise Exception(f"Invalid direction: {direction}")
