import copy
import os
import shutil
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtGui import QColor, QImage, QPainter, QStaticText, QPen, QTransform
from vdfparse import VDFParse

from factoriobalancers import common, BalancerBlueprint, Belt, Node
from factoriobalancers.BPEntity import BPEntity, Axis, Direction, Priority, Rotation, IOType, belt_levels
from factoriobalancers.QtAppInst import app

assert app, f"Need QApplication instance for {__name__}"

logger = common.setup_logger(__name__)

draw_entity_ids = False

ss_populated = False
no_factorio_warning_given = False

asset_dir = "assets"

ss_imgs: dict[str, QImage] = {}
sprites = {}


class FactorioNotFoundException(Exception):
    pass


def fetch_assets():
    logger.debug("Fetching assets from Factorio")

    os.makedirs(asset_dir, exist_ok=True)

    # taken from Factorio-SAT

    if sys.platform.startswith("linux"):
        steam_directory = os.path.expanduser("~/.steam")
    elif sys.platform.startswith("win32"):
        steam_directory = "C:\\Program Files (x86)\\Steam"
    elif sys.platform.startswith("darwin"):
        steam_directory = os.path.expanduser("~/Library/Application Support/Steam")
    else:
        raise FactorioNotFoundException("Unknown platform: {}".format(sys.platform))

    steam_directory = Path(steam_directory)

    if not Path.exists(steam_directory):
        raise FactorioNotFoundException(
            "No steam installation found at: {}".format(steam_directory)
        )

    game_directories = []

    lib_folders_file = steam_directory / "steamapps" / "libraryfolders.vdf"
    vdf = VDFParse(str(lib_folders_file))
    lib_folders = vdf["libraryfolders"]

    i = 0
    while True:
        lib_node = lib_folders[f"{i}"]
        if not lib_node.GetNode():
            break
        path_str = lib_node["path"].ToString().replace('"', "")
        logger.debug(f"Found Steam library at {path_str}")
        game_directories.append(path_str)
        i = i + 1

    game_directory = None
    for x in game_directories:
        path_to_check = Path(x) / "steamapps" / "common" / "Factorio"
        logger.debug(f"Checking for factorio install at {path_to_check}")
        if Path.exists(path_to_check):
            game_directory = path_to_check
            logger.debug("Found install.")
            break

    if game_directory is None:
        raise FactorioNotFoundException("No Factorio installation found")

    mac_path = game_directory / "factorio.app" / "Contents"
    if Path.exists(mac_path):
        game_directory = mac_path

    game_directory = game_directory / "data"

    # pull arrow for splitter priority
    dest_ss_path = Path(asset_dir) / "indication-arrow.png"
    if not Path.exists(dest_ss_path):
        source_file = str(game_directory / "core" / "graphics" / "arrows" / "indication-arrow.png")
        logger.debug(f"Copying: {source_file} -> {dest_ss_path}")
        shutil.copyfile(source_file, dest_ss_path)

    # pull entities of interest
    entity_dirs = ["base", "space-age"]
    entity_dirs = [
        game_directory / x / "graphics" / "entity" for x in entity_dirs
    ]

    spritesheet_paths_base = [
        Path(BPEntity.NAME_BELT) / "transport-belt.png",
        Path(BPEntity.NAME_SPLITTER) / "splitter-east.png",
        Path(BPEntity.NAME_SPLITTER) / "splitter-east-top_patch.png",
        Path(BPEntity.NAME_SPLITTER) / "splitter-north.png",
        Path(BPEntity.NAME_SPLITTER) / "splitter-south.png",
        Path(BPEntity.NAME_SPLITTER) / "splitter-west.png",
        Path(BPEntity.NAME_SPLITTER) / "splitter-west-top_patch.png",
        Path(BPEntity.NAME_UNDERGROUND) / "underground-belt-structure.png",
    ]

    spritesheet_paths = copy.deepcopy(spritesheet_paths_base)

    anchors = [BPEntity.NAME_BELT, BPEntity.NAME_SPLITTER, BPEntity.NAME_UNDERGROUND]
    for level in belt_levels:
        if level.name == "normal":
            continue
        prefix = level.prefix()
        prefixed_ss_paths = copy.deepcopy(spritesheet_paths_base)
        for anchor in anchors:
            prefixed_ss_paths = [
                Path(str(x).replace(anchor, f"{prefix}{anchor}"))
                for x in prefixed_ss_paths
            ]
        spritesheet_paths.extend(prefixed_ss_paths)

    for ss_path in spritesheet_paths:
        found_ss = False
        for entity_dir in entity_dirs:
            full_ss_path = entity_dir / ss_path
            if not Path.exists(full_ss_path):
                continue

            found_ss = True

            dest_ss_path = Path(asset_dir) / ss_path.name
            if Path.exists(dest_ss_path):
                # skip copying
                break

            source_file = str(full_ss_path)
            logger.debug(f"Copying: {source_file} -> {dest_ss_path}")

            if full_ss_path.is_file():
                shutil.copyfile(source_file, dest_ss_path)
            else:
                shutil.copy(source_file, dest_ss_path)

            break

        if not found_ss:
            raise RuntimeError("No sprite sheet found for {}".format(ss_path))


def populate_spritesheets():

    global ss_populated

    if ss_populated:
        logger.debug("Spritesheets already populated")
        return

    fetch_assets()

    logger.debug("Populating spritesheets")

    for file in os.listdir(asset_dir):
        filename = os.fsdecode(file)
        if filename.endswith(".png"):
            logger.debug(os.path.join(asset_dir, filename))
            ss_imgs[filename] = QImage(os.path.join(asset_dir, filename))

    ss_populated = True


class Sprite:
    def __init__(self, img: QImage = QImage(), offset: QPoint = QPoint(0, 0)):
        self.img = img
        self.offset = offset

    @staticmethod
    def from_sprite(arg: Sprite):
        img = arg.img.copy()
        offset = copy.deepcopy(arg.offset)
        return Sprite(img, offset)

    def add(self, other: Sprite | QImage) -> Sprite:

        if isinstance(other, QImage):
            other = Sprite(other)

        new_offset = QPoint(
            min(self.offset.x(), other.offset.x()),
            min(self.offset.y(), other.offset.y()),
        )

        # make new image with size enough for both, accounting for offset difference
        min_x = min(self.offset.x(), other.offset.x())
        max_x = max(
            self.offset.x() + self.img.width(), other.offset.x() + other.img.width()
        )
        min_y = min(self.offset.y(), other.offset.y())
        max_y = max(
            self.offset.y() + self.img.height(), other.offset.y() + other.img.height()
        )
        new_img = QImage(max_x - min_x + 1, max_y - min_y + 1, self.img.format())
        new_img.fill(QColor(0, 0, 0, 0))

        p = QPainter(new_img)
        p.drawImage(self.offset - new_offset, self.img)
        p.drawImage(other.offset - new_offset, other.img)

        self.img = new_img
        self.offset = new_offset

        return self


tile_size = QSize(64, 64)
sprite_window = QSize(92, 92)

tile_offset = QPoint(
    int((sprite_window.width() - tile_size.width()) / 2),
    int((sprite_window.height() - tile_size.height()) / 2),
)


def get_tbelt_sprite(entity: BPEntity) -> Sprite:

    ss_y_offsets = [
        (Direction.RIGHT, Rotation.NONE, IOType.NONE),
        (Direction.LEFT, Rotation.NONE, IOType.NONE),
        (Direction.UP, Rotation.NONE, IOType.NONE),
        (Direction.DOWN, Rotation.NONE, IOType.NONE),
        (Direction.UP, Rotation.CW, IOType.NONE),
        (Direction.RIGHT, Rotation.CCW, IOType.NONE),
        (Direction.UP, Rotation.CCW, IOType.NONE),
        (Direction.LEFT, Rotation.CW, IOType.NONE),
        (Direction.RIGHT, Rotation.CW, IOType.NONE),
        (Direction.DOWN, Rotation.CCW, IOType.NONE),
        (Direction.LEFT, Rotation.CCW, IOType.NONE),
        (Direction.DOWN, Rotation.CW, IOType.NONE),
        (Direction.UP, Rotation.NONE, IOType.OUTPUT),
        (Direction.DOWN, Rotation.NONE, IOType.INPUT),
        (Direction.RIGHT, Rotation.NONE, IOType.OUTPUT),
        (Direction.LEFT, Rotation.NONE, IOType.INPUT),
        (Direction.DOWN, Rotation.NONE, IOType.OUTPUT),
        (Direction.UP, Rotation.NONE, IOType.INPUT),
        (Direction.LEFT, Rotation.NONE, IOType.OUTPUT),
        (Direction.RIGHT, Rotation.NONE, IOType.INPUT),
    ]
    ss_y_offset = ss_y_offsets.index((entity.direction, entity.bend, entity.type))

    # take sprite from column 15 cause it has a more clear arrow position for each spritesheet
    ss_x_offset = 15

    init_sprite_loc = QPoint(32, 38)
    sprite_spacing = 128

    sprite_rect = QRect(
        init_sprite_loc
        + QPoint(sprite_spacing * ss_x_offset, sprite_spacing * ss_y_offset)
        - tile_offset,
        sprite_window,
    )

    return Sprite(ss_imgs[f"{entity.name}.png"].copy(sprite_rect), tile_offset * (-1))


def get_tbelt_sprite_under(entity: BPEntity) -> Sprite:
    belt_entity = BPEntity()
    belt_entity.name = f"{entity.prefix()}transport-belt"
    belt_entity.direction = entity.direction
    belt_entity.bend = Rotation.NONE
    belt_entity.type = entity.type

    return get_tbelt_sprite(belt_entity)


def get_splitter_sprite(entity: BPEntity) -> Sprite:

    if entity.direction.axis == Axis.VERTICAL:
        offset = QPoint(-64, 0)
    else:
        offset = QPoint(0, -64)

    belt_sprite = get_tbelt_sprite_under(entity)

    ans = Sprite.from_sprite(belt_sprite)

    # add belt twice in two splitter squares
    ans.add(Sprite(belt_sprite.img, belt_sprite.offset + offset))

    # default to up config
    arrow_rot_deg = 0

    # position of the 42x42 sprite within sprite_rect
    arrow_offsets = {
        (Direction.LEFT,  IOType.OUTPUT): QPoint(11, -7),
        (Direction.LEFT,  IOType.INPUT):  QPoint(11, 24),
        (Direction.RIGHT, IOType.OUTPUT): QPoint(75, -7),
        (Direction.RIGHT, IOType.INPUT):  QPoint(75, 24),
    }

    splitter_sprite = Sprite()
    if entity.direction == Direction.UP:

        sprite_rect = QRect(2, 5, 157, 63)
        sprite_offset = QPoint(1, -8)

        if "turbo" in entity.prefix():
            sprite_rect = QRect(0, 1, 157, 63)

        splitter_sprite = Sprite(
            ss_imgs[f"{entity.name}-north.png"].copy(sprite_rect),
            offset + sprite_offset,
        )

    elif entity.direction == Direction.DOWN:

        sprite_rect = QRect(0, 5, 163, 58)
        sprite_offset = QPoint(-10, -4)

        if "turbo" in entity.prefix():
            sprite_rect = QRect(0, 4, 163, 58)

        splitter_sprite = Sprite(
            ss_imgs[f"{entity.name}-south.png"].copy(sprite_rect),
            offset + sprite_offset,
        )

        arrow_rot_deg = 180

        arrow_offsets = {
            (Direction.LEFT,  IOType.OUTPUT): QPoint(85, 22),
            (Direction.LEFT,  IOType.INPUT):  QPoint(85, -10),
            (Direction.RIGHT, IOType.OUTPUT): QPoint(21, 22),
            (Direction.RIGHT, IOType.INPUT):  QPoint(21, -10),
        }

    elif entity.direction == Direction.LEFT:

        top_sprite_rect = QRect(5, 3, 88, 93)

        splitter_sprite = Sprite(
            ss_imgs[f"{entity.name}-west-top_patch.png"].copy(top_sprite_rect),
            offset + QPoint(-5, -17),
        )

        bot_sprite_rect = QRect(5, 3, 88, 83)
        if "turbo" in entity.prefix():
            bot_sprite_rect = QRect(0, 1, 88, 83)

        splitter_sprite.add(
            Sprite(
                ss_imgs[f"{entity.name}-west.png"].copy(bot_sprite_rect),
                offset + QPoint(-5, -17 + 65),
            )
        )

        arrow_rot_deg = -90

        arrow_offsets = {
            (Direction.LEFT,  IOType.OUTPUT): QPoint(-5, 92),
            (Direction.LEFT,  IOType.INPUT):  QPoint(27, 92),
            (Direction.RIGHT, IOType.OUTPUT): QPoint(-5, 28),
            (Direction.RIGHT, IOType.INPUT):  QPoint(27, 28),
        }

    elif entity.direction == Direction.RIGHT:

        top_sprite_rect = QRect(3, 6, 86, 98)
        if "turbo" in entity.prefix():
            top_sprite_rect = QRect(3, 4, 86, 98)

        splitter_sprite = Sprite(
            ss_imgs[f"{entity.name}-east-top_patch.png"].copy(top_sprite_rect),
            offset + QPoint(-1, -17),
        )

        bot_sprite_rect = QRect(4, 1, 85, 83)
        if "turbo" in entity.prefix():
            bot_sprite_rect = QRect(0, 1, 85, 83)

        splitter_sprite.add(
            Sprite(
                ss_imgs[f"{entity.name}-east.png"].copy(bot_sprite_rect),
                offset + QPoint(0, -17 + 71),
            )
        )

        arrow_rot_deg = 90

        arrow_offsets = {
            (Direction.LEFT,  IOType.OUTPUT): QPoint(29, 33),
            (Direction.LEFT,  IOType.INPUT):  QPoint(-4, 33),
            (Direction.RIGHT, IOType.OUTPUT): QPoint(29, 96),
            (Direction.RIGHT, IOType.INPUT):  QPoint(-4, 96),
        }

    else:
        raise RuntimeError(f"Invalid direction: {entity.direction}")

    ans.add(splitter_sprite)

    # adjust offsets from relative to splitter sprite, to global
    for k, v in arrow_offsets.items():
        arrow_offsets[k] = v + splitter_sprite.offset

    # default arrow sprite points up
    arrow_img = ss_imgs["indication-arrow.png"]
    arrow_img = arrow_img.scaled(QSize(42, 42))
    arrow_img = arrow_img.transformed(QTransform().rotate(arrow_rot_deg))
    arrow_sprite = Sprite(arrow_img)

    offsets_to_use = []

    # get offsets we will need
    for splitter_side in (entity, entity.splitter_sibling):
        for io_type in (IOType.INPUT, IOType.OUTPUT):
            if splitter_side.has_priority(io_type):
                offsets_to_use.append(arrow_offsets[(splitter_side.get_splitter_side(), io_type)])

    for offset in offsets_to_use:
        arrow_sprite.offset = offset
        ans.add(arrow_sprite)

    if entity.filter:
        offset = arrow_offsets[(Direction.RIGHT if entity.output_priority == Priority.RIGHT else Direction.LEFT, IOType.OUTPUT)]

        filter_icon_img = QImage(30, 30, ans.img.format())
        filter_icon_img.fill(QColor(209, 59, 58))
        offset += QPoint(6, 6)

        ans.add(Sprite(filter_icon_img, offset))

    return ans


def get_underground_belt_sprite(entity: BPEntity) -> Sprite:

    opening_dir = entity.opening_dir()

    belt_sprite = get_tbelt_sprite_under(entity)

    ans = Sprite.from_sprite(belt_sprite)

    sprite_rect = QRect(0, 0, 1, 1)
    offset = QPoint(0, 0)
    if opening_dir == Direction.UP:
        sprite_rect = QRect(447, 73 if entity.type == IOType.OUTPUT else 265, 108, 62)
        offset = QPoint(1, 0)
    if opening_dir == Direction.DOWN:
        sprite_rect = QRect(63, 65 if entity.type == IOType.OUTPUT else 257, 108, 70)
        offset = QPoint(1, 0)
    if opening_dir == Direction.LEFT:
        sprite_rect = QRect(259, 54 if entity.type == IOType.OUTPUT else 246, 84, 80)
        offset = QPoint(0, -10)
    if opening_dir == Direction.RIGHT:
        sprite_rect = QRect(639, 54 if entity.type == IOType.OUTPUT else 246, 98, 81)
        offset = QPoint(0, -10)

    return ans.add(
        Sprite(ss_imgs[f"{entity.name}-structure.png"].copy(sprite_rect), offset)
    )


def get_sprite_by_entity(entity: BPEntity) -> Sprite:

    entity_key = (entity.name, entity.direction, entity.type, entity.bend, entity.input_priority, entity.output_priority, entity.filter)

    if entity_key not in sprites:

        sprites[entity_key] = Sprite()

        if entity.is_belt():
            sprites[entity_key] = get_tbelt_sprite(entity)

        if entity.is_splitter():
            sprites[entity_key] = get_splitter_sprite(entity)

        if entity.is_underground():
            sprites[entity_key] = get_underground_belt_sprite(entity)

    return sprites[entity_key]


def drawEntityTo(
    entity: BPEntity,
    p: QPainter,
    net_mapping: Optional[dict[BPEntity, Belt.Belt | Node.Node]] = None,
):

    if not entity.is_real():
        # logger.debug(f"Not real...")
        return

    r_y, r_x = entity.pos

    # logger.debug(f"Drawing entity {str(entity)} at ({r_x}, {r_y})")

    sprite_pos = QPoint(r_x, r_y) * tile_size.width()

    sprite = get_sprite_by_entity(entity)
    p.drawImage(sprite_pos + sprite.offset, sprite.img)

    if (
        common.debug
        and draw_entity_ids
        and net_mapping is not None
        and entity in net_mapping
    ):
        node = net_mapping[entity]
        p.drawStaticText(sprite_pos, QStaticText(str(node) + f" ({hex(node.id)[2:]})"))


def paintBpTo(bp: BalancerBlueprint.BalancerBlueprint, p: QPainter):

    if common.debug and draw_entity_ids and bp.net_mapping is None:
        bp.get_network()

    if not ss_populated:
        try:
            populate_spritesheets()
        except FactorioNotFoundException:
            global no_factorio_warning_given
            if not no_factorio_warning_given:
                logger.warning(
                    "Factorio installation not found, skipping render for all calls (this will result in a blank image)"
                )
                no_factorio_warning_given = True
            return

    p.save()

    # logger.debug(f"BP Dimensions: {bp.width=}, {bp.height=}")
    for y in range(bp.height):
        for x in range(bp.width):
            entity = bp.entity_grid[y][x]
            if entity.is_belt():
                # logger.debug(f"--Drawing entity at {x}, {y}")
                drawEntityTo(entity, p, net_mapping=bp.net_mapping)
    for y in range(bp.height):
        for x in range(bp.width):
            entity = bp.entity_grid[y][x]
            if not entity.is_belt():
                # logger.debug(f"Drawing nonbelt at {x}, {y} ({hex(id(entity))[3:]})")
                drawEntityTo(entity, p, net_mapping=bp.net_mapping)

    p.restore()


def renderBpToQImage(bp: BalancerBlueprint.BalancerBlueprint) -> QImage:

    if len(bp.entity_grid) == 0:
        return QImage()

    sprite_overhead_px = 16

    height = (len(bp.entity_grid) * tile_size.height()) + sprite_overhead_px
    width = len(bp.entity_grid[0]) * tile_size.width()
    img = QImage(width, height, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))

    with QPainter(img) as painter:

        painter.save()

        painter.translate(0, sprite_overhead_px)
        painter.setPen(QPen(QColor(255, 255, 255)))

        paintBpTo(bp, painter)

        painter.restore()

    return img


def renderBpToFile(bp: BalancerBlueprint.BalancerBlueprint, filename: str):

    img = renderBpToQImage(bp)

    file_extension = ".webp"

    if len(Path(filename).parts) > 1:
        # if filename is already a path, use it as is
        filepath = filename
    else:
        # otherwise, use the output folder
        filepath = str(Path(common.output_folder) / filename)

    if not filepath.endswith(file_extension):
        filepath += file_extension

    logger.debug(f"Rendering blueprint to {filepath}")

    img.save(filepath, None, 40)
