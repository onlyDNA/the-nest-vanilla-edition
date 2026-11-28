"""Build nest_screens-1.0.0-neoforge-26.3.jar — 100% standalone, ultra-optimized multimedia screens built on nest_lib."""

import glob
import json
import os
import shutil
import struct
import subprocess
import zipfile
import zlib

ROOT = r"c:\Users\katen\Desktop\Minecraft Modpack"
WORK = os.path.join(ROOT, "scratch", "nest_screens_build")
SRC_DIR = os.path.join(WORK, "src")
CLS_DIR = os.path.join(WORK, "classes")
RES_DIR = os.path.join(WORK, "resources")
NEST_LIB_JAR = os.path.join(ROOT, "overrides", "mods", "nest_lib-1.0.0-neoforge-26.3.jar")
WATERMEDIA_JAR = os.path.join(ROOT, "scratch", "watermedia_api", "watermedia-3.0.3.jar")
OUT_JAR = os.path.join(ROOT, "overrides", "mods", "nest_screens-1.0.0-neoforge-26.3.jar")

JAVAC = r"C:\Users\katen\.jdks\openjdk-26.0.1\bin\javac.exe"
LIB_ROOT = r"C:\Users\katen\curseforge\minecraft\Install\libraries"
MC_PATCHED = os.path.join(
    LIB_ROOT,
    r"net\neoforged\minecraft-client-patched\26.3.0.103\minecraft-client-patched-26.3.0.103.jar",
)
NF_UNIV = os.path.join(
    LIB_ROOT,
    r"net\neoforged\neoforge\26.3.0.103\neoforge-26.3.0.103-universal.jar",
)

MODS_TOML = """modLoader = "javafml"
loaderVersion = "[1,)"
license = "All Rights Reserved"

[[mods]]
modId = "nest_screens"
version = "1.0.0"
displayName = "The Nest — Cinema & Media Screens"
authors = "The Nest"
description = '''100% custom standalone in-world video, stream, GIF & image display mod for Minecraft 26.3 built purely on nest_lib. Uses OpenGL double-PBO DMA uploads, OpenAL 3D spatial audio, zero-allocation frame streaming, smart resolution capping, and automatic out-of-range decoder unloading.'''

[[dependencies.nest_screens]]
modId = "neoforge"
type = "required"
versionRange = "[26.3.0.48-beta,)"
ordering = "NONE"
side = "BOTH"

[[dependencies.nest_screens]]
modId = "minecraft"
type = "required"
versionRange = "[26.3,26.4)"
ordering = "NONE"
side = "BOTH"

[[dependencies.nest_screens]]
modId = "nest_lib"
type = "required"
versionRange = "[1.0.0,)"
ordering = "AFTER"
side = "BOTH"

[[dependencies.nest_screens]]
modId = "watermedia"
type = "required"
versionRange = "[3.0.0,)"
ordering = "AFTER"
side = "CLIENT"
"""


def _make_png(width: int, height: int, px: list[tuple[int, int, int, int]]) -> bytes:
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        row = y * width
        for x in range(width):
            r, g, b, a = px[row + x]
            raw.extend((r & 255, g & 255, b & 255, a & 255))

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _png_frame_chassis() -> bytes:
    w, h = 16, 16
    RIM_LIGHT = (64, 72, 92, 255)
    RIM_DARK = (32, 37, 48, 255)
    BEZEL = (20, 23, 31, 255)
    GLASS = (11, 13, 19, 255)
    SHEEN = (18, 22, 33, 255)
    GOLD = (229, 169, 60, 255)
    LED = (70, 220, 140, 255)
    px = [BEZEL] * (w * h)
    for y in range(h):
        for x in range(w):
            if x == 0 or y == 0:
                px[y * w + x] = RIM_LIGHT
            elif x == 15 or y == 15:
                px[y * w + x] = RIM_DARK
            elif 2 <= x <= 13 and 2 <= y <= 13:
                px[y * w + x] = SHEEN if (x + y) in (6, 7) else GLASS
    # Accent & standby LED along bottom bezel
    px[14 * w + 12] = GOLD
    px[14 * w + 13] = LED
    return _make_png(w, h, px)


def _png_projector() -> bytes:
    w, h = 16, 16
    BODY = (34, 38, 50, 255)
    TOP_EDGE = (62, 70, 88, 255)
    DARK = (20, 23, 31, 255)
    VENT = (14, 16, 22, 255)
    LENS_OUTER = (42, 110, 145, 255)
    LENS_CORE = (115, 225, 255, 255)
    LENS_SPEC = (225, 250, 255, 255)
    GOLD = (229, 169, 60, 255)
    px = [BODY] * (w * h)
    for y in range(h):
        for x in range(w):
            if x == 0 or y == 0:
                px[y * w + x] = TOP_EDGE
            elif x == 15 or y == 15:
                px[y * w + x] = DARK
            elif 2 <= y <= 4 and x in (3, 5, 7, 9, 11, 13):
                px[y * w + x] = VENT
    # Lens circle in center-bottom region for north/front mapping
    for y in range(6, 12):
        for x in range(5, 11):
            px[y * w + x] = DARK
    for y in range(7, 11):
        for x in range(6, 10):
            px[y * w + x] = LENS_CORE if (7 <= x <= 8 and 7 <= y <= 9) else LENS_OUTER
    px[7 * w + 7] = LENS_SPEC
    px[2 * w + 2] = GOLD
    px[3 * w + 2] = GOLD
    return _make_png(w, h, px)


def _png_screen_blank() -> bytes:
    w, h = 16, 16
    BG = (15, 17, 23, 255)
    GRID = (22, 26, 35, 255)
    px = [BG] * (w * h)
    for y in range(h):
        for x in range(w):
            if x == 0 or y == 0 or x == 15 or y == 15:
                px[y * w + x] = GRID
    return _make_png(w, h, px)


def _png_remote() -> bytes:
    w, h = 16, 16
    TRANS = (0, 0, 0, 0)
    SHELL = (32, 36, 46, 255)
    BORDER = (60, 66, 84, 255)
    BTN = (200, 208, 224, 255)
    ACCENT = (229, 169, 60, 255)
    LED = (70, 220, 130, 255)
    px = [TRANS] * (w * h)
    for y in range(2, 15):
        for x in range(5, 11):
            if x in (5, 10) or y in (2, 14):
                px[y * w + x] = BORDER
            else:
                px[y * w + x] = SHELL
    px[1 * w + 7] = LED
    px[1 * w + 8] = LED
    px[4 * w + 7] = ACCENT
    px[4 * w + 8] = ACCENT
    for yy in (6, 8, 10, 12):
        px[yy * w + 7] = BTN
        px[yy * w + 8] = BTN
    return _make_png(w, h, px)


FILES: dict[str, str] = {}

# 1. Main Mod Class
FILES["com/thenest/screens/NestScreensMod.java"] = """package com.thenest.screens;

import com.mojang.logging.LogUtils;
import com.thenest.lib.registry.NestCreativeTab;
import com.thenest.screens.net.OpenScreenGuiPayload;
import com.thenest.screens.net.ReportDurationPayload;
import com.thenest.screens.net.ScreenActionPayload;
import com.thenest.screens.net.ScreenInteractPayload;
import com.thenest.screens.net.SyncScreenPayload;
import net.minecraft.world.item.CreativeModeTabs;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.common.Mod;
import net.neoforged.fml.loading.FMLEnvironment;
import net.neoforged.neoforge.event.BuildCreativeModeTabContentsEvent;
import net.neoforged.neoforge.network.event.RegisterPayloadHandlersEvent;
import net.neoforged.neoforge.network.registration.PayloadRegistrar;
import org.slf4j.Logger;

@Mod(NestScreensMod.MODID)
public final class NestScreensMod {
    public static final String MODID = "nest_screens";
    public static final Logger LOGGER = LogUtils.getLogger();

    public NestScreensMod(IEventBus modBus) {
        ModContent.BLOCKS.register(modBus);
        ModContent.ITEMS.register(modBus);
        ModContent.BLOCK_ENTITIES.register(modBus);

        modBus.addListener(this::registerPayloads);
        modBus.addListener(this::populateCreativeTabs);

        NestCreativeTab.setIcon(() -> new net.minecraft.world.item.ItemStack(ModContent.MEDIA_FRAME_ITEM.get()));
        NestCreativeTab.addItem(ModContent.MEDIA_FRAME_ITEM);
        NestCreativeTab.addItem(ModContent.MEDIA_PROJECTOR_ITEM);
        NestCreativeTab.addItem(ModContent.MEDIA_REMOTE_ITEM);

        if (FMLEnvironment.getDist().isClient()) {
            com.thenest.screens.client.NestScreensClient.init(modBus);
        }
        LOGGER.info("[NestScreens] Registered Cinema & Media Screens v1.0.0");
    }

    private void registerPayloads(RegisterPayloadHandlersEvent event) {
        PayloadRegistrar reg = event.registrar("1").optional();
        OpenScreenGuiPayload.registerInto(reg);
        ScreenActionPayload.registerInto(reg);
        ScreenInteractPayload.registerInto(reg);
        SyncScreenPayload.registerInto(reg);
        ReportDurationPayload.registerInto(reg);
    }

    private void populateCreativeTabs(BuildCreativeModeTabContentsEvent event) {
        if (event.getTabKey() == CreativeModeTabs.FUNCTIONAL_BLOCKS || event.getTabKey() == CreativeModeTabs.REDSTONE_BLOCKS) {
            event.accept(ModContent.MEDIA_FRAME_ITEM.get());
            event.accept(ModContent.MEDIA_PROJECTOR_ITEM.get());
        } else if (event.getTabKey() == CreativeModeTabs.TOOLS_AND_UTILITIES) {
            event.accept(ModContent.MEDIA_REMOTE_ITEM.get());
        }
    }
}
"""

# 2. Content Registry (Blocks, Items, BlockEntities)
FILES["com/thenest/screens/ModContent.java"] = """package com.thenest.screens;

import com.thenest.screens.common.MediaRemoteItem;
import com.thenest.screens.common.MediaScreenBlock;
import com.thenest.screens.common.ScreenBlockEntity;
import net.minecraft.core.registries.Registries;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

public final class ModContent {
    public static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(NestScreensMod.MODID);
    public static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(NestScreensMod.MODID);
    public static final DeferredRegister<BlockEntityType<?>> BLOCK_ENTITIES =
            DeferredRegister.create(Registries.BLOCK_ENTITY_TYPE, NestScreensMod.MODID);

    public static final DeferredBlock<MediaScreenBlock> MEDIA_FRAME = BLOCKS.registerBlock(
            "media_frame",
            props -> new MediaScreenBlock(props, false),
            props -> props.strength(1.8f, 6.0f).sound(SoundType.METAL).noOcclusion()
    );

    public static final DeferredBlock<MediaScreenBlock> MEDIA_PROJECTOR = BLOCKS.registerBlock(
            "media_projector",
            props -> new MediaScreenBlock(props, true),
            props -> props.strength(1.8f, 6.0f).sound(SoundType.METAL).noOcclusion()
    );

    public static final DeferredItem<BlockItem> MEDIA_FRAME_ITEM =
            ITEMS.registerSimpleBlockItem("media_frame", MEDIA_FRAME);

    public static final DeferredItem<BlockItem> MEDIA_PROJECTOR_ITEM =
            ITEMS.registerSimpleBlockItem("media_projector", MEDIA_PROJECTOR);

    public static final DeferredItem<MediaRemoteItem> MEDIA_REMOTE_ITEM =
            ITEMS.registerItem("media_remote", MediaRemoteItem::new, props -> props.stacksTo(1));

    public static final DeferredHolder<BlockEntityType<?>, BlockEntityType<ScreenBlockEntity>> SCREEN_BE =
            BLOCK_ENTITIES.register("screen", () -> new BlockEntityType<>(
                    ScreenBlockEntity::new,
                    MEDIA_FRAME.get(),
                    MEDIA_PROJECTOR.get()
            ));

    private ModContent() {}
}
"""

# 3. Screen Data Snapshot Record (Shared Server/Client State)
FILES["com/thenest/screens/common/ScreenStateData.java"] = """package com.thenest.screens.common;

import com.thenest.lib.net.NestNet;
import com.thenest.lib.util.NestMath;
import com.thenest.lib.util.NestUrlUtil;
import io.netty.buffer.ByteBuf;
import net.minecraft.network.codec.StreamCodec;

public record ScreenStateData(
        String url,
        int width10,
        int height10,
        int offsetX10,
        int offsetY10,
        int offsetZ10,
        int pitchDeg,
        int volume,
        int minDist,
        int maxDist,
        int brightness,
        int fitMode,
        boolean emissive,
        boolean doubleSided,
        boolean loop,
        boolean muted,
        boolean playing,
        boolean paused,
        boolean flipY,
        boolean locked,
        String ownerUuid,
        String ownerName,
        long positionMs,
        long durationMs,
        long stateSeq
) {
    public static final StreamCodec<ByteBuf, ScreenStateData> STREAM_CODEC = new StreamCodec<>() {
        private final StreamCodec<ByteBuf, String> urlCodec = NestNet.boundedUtf8(NestUrlUtil.MAX_URL_LENGTH);
        private final StreamCodec<ByteBuf, String> shortCodec = NestNet.boundedUtf8(64);

        @Override
        public ScreenStateData decode(ByteBuf buf) {
            String url = urlCodec.decode(buf);
            int w10 = buf.readShort();
            int h10 = buf.readShort();
            int ox10 = buf.readShort();
            int oy10 = buf.readShort();
            int oz10 = buf.readShort();
            int pitch = buf.readShort();
            int vol = buf.readByte() & 0xFF;
            int minD = buf.readShort();
            int maxD = buf.readShort();
            int bright = buf.readByte() & 0xFF;
            int fit = buf.readByte() & 0xFF;
            int flags = buf.readShort() & 0xFFFF;
            String ownerUuid = shortCodec.decode(buf);
            String ownerName = shortCodec.decode(buf);
            long posMs = buf.readLong();
            long durMs = buf.readLong();
            long seq = buf.readLong();
            return new ScreenStateData(
                    url, w10, h10, ox10, oy10, oz10, pitch, vol, minD, maxD, bright, fit,
                    (flags & 1) != 0,
                    (flags & 2) != 0,
                    (flags & 4) != 0,
                    (flags & 8) != 0,
                    (flags & 16) != 0,
                    (flags & 32) != 0,
                    (flags & 64) != 0,
                    (flags & 128) != 0,
                    ownerUuid, ownerName, posMs, durMs, seq
            );
        }

        @Override
        public void encode(ByteBuf buf, ScreenStateData d) {
            urlCodec.encode(buf, d.url);
            buf.writeShort(d.width10);
            buf.writeShort(d.height10);
            buf.writeShort(d.offsetX10);
            buf.writeShort(d.offsetY10);
            buf.writeShort(d.offsetZ10);
            buf.writeShort(d.pitchDeg);
            buf.writeByte(d.volume);
            buf.writeShort(d.minDist);
            buf.writeShort(d.maxDist);
            buf.writeByte(d.brightness);
            buf.writeByte(d.fitMode);
            int flags = (d.emissive ? 1 : 0)
                    | (d.doubleSided ? 2 : 0)
                    | (d.loop ? 4 : 0)
                    | (d.muted ? 8 : 0)
                    | (d.playing ? 16 : 0)
                    | (d.paused ? 32 : 0)
                    | (d.flipY ? 64 : 0)
                    | (d.locked ? 128 : 0);
            buf.writeShort(flags);
            shortCodec.encode(buf, d.ownerUuid);
            shortCodec.encode(buf, d.ownerName);
            buf.writeLong(d.positionMs);
            buf.writeLong(d.durationMs);
            buf.writeLong(d.stateSeq);
        }
    };

    public float widthBlocks() {
        return NestMath.clamp(width10, 5, 160) / 10.0f;
    }

    public float heightBlocks() {
        return NestMath.clamp(height10, 5, 90) / 10.0f;
    }

    public float offsetXBlocks() {
        return NestMath.clamp(offsetX10, -80, 80) / 10.0f;
    }

    public float offsetYBlocks() {
        return NestMath.clamp(offsetY10, -80, 80) / 10.0f;
    }

    public float offsetZBlocks() {
        return NestMath.clamp(offsetZ10, -80, 80) / 10.0f;
    }
}
"""

FILES["com/thenest/screens/common/ScreenGeometry.java"] = """package com.thenest.screens.common;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.phys.Vec3;

/**
 * Exact 3D oriented screen-panel geometry matching MediaScreenRenderer.submit().
 * Allows interacting with any point or corner of a resized/offset/tilted screen.
 */
public final class ScreenGeometry {
    private ScreenGeometry() {}

    public static float yRotDeg(Direction facing) {
        return switch (facing) {
            case SOUTH -> 0.0f;
            case WEST -> -90.0f;
            case NORTH -> 180.0f;
            case EAST -> 90.0f;
            default -> 0.0f;
        };
    }

    /**
     * Returns hit distance t >= 0 along (eye + dir * t) against the oriented screen panel,
     * or -1.0 if missed or farther than maxDist.
     */
    public static double raycastPanel(BlockPos pos, Direction facing, boolean projector, ScreenStateData d,
                                      Vec3 eye, Vec3 dir, double maxDist) {
        if (d == null) return -1.0;

        // Pivot at block center
        double px = eye.x - (pos.getX() + 0.5);
        double py = eye.y - (pos.getY() + 0.5);
        double pz = eye.z - (pos.getZ() + 0.5);

        // Inverse Y rotation (-yRotDeg)
        double radY = Math.toRadians(-yRotDeg(facing));
        double cy = Math.cos(radY);
        double sy = Math.sin(radY);
        double ox1 = px * cy + pz * sy;
        double oy1 = py;
        double oz1 = -px * sy + pz * cy;

        double dx1 = dir.x * cy + dir.z * sy;
        double dy1 = dir.y;
        double dz1 = -dir.x * sy + dir.z * cy;

        // Subtract screen local translation
        ox1 -= d.offsetXBlocks();
        oy1 -= d.offsetYBlocks();
        oz1 -= d.offsetZBlocks();

        // Inverse X pitch rotation (-pitchDeg)
        double lx = ox1, ly = oy1, lz = oz1;
        double ldx = dx1, ldy = dy1, ldz = dz1;
        if (d.pitchDeg() != 0) {
            double radX = Math.toRadians(-d.pitchDeg());
            double cx = Math.cos(radX);
            double sx = Math.sin(radX);
            ly = oy1 * cx - oz1 * sx;
            lz = oy1 * sx + oz1 * cx;
            ldy = dy1 * cx - dz1 * sx;
            ldz = dy1 * sx + dz1 * cx;
        }

        double baseZ = projector ? 0.0 : -0.24;
        double halfW = d.widthBlocks() * 0.5 + 0.06;
        double halfH = d.heightBlocks() * 0.5 + 0.06;
        double minX = -halfW, maxX = halfW;
        double minY = -halfH, maxY = halfH;
        double minZ = baseZ - 0.06, maxZ = baseZ + 0.06;

        double tMin = 0.0;
        double tMax = maxDist;

        // X slab
        if (Math.abs(ldx) < 1e-8) {
            if (lx < minX || lx > maxX) return -1.0;
        } else {
            double inv = 1.0 / ldx;
            double t1 = (minX - lx) * inv;
            double t2 = (maxX - lx) * inv;
            if (t1 > t2) { double tmp = t1; t1 = t2; t2 = tmp; }
            tMin = Math.max(tMin, t1);
            tMax = Math.min(tMax, t2);
            if (tMin > tMax) return -1.0;
        }

        // Y slab
        if (Math.abs(ldy) < 1e-8) {
            if (ly < minY || ly > maxY) return -1.0;
        } else {
            double inv = 1.0 / ldy;
            double t1 = (minY - ly) * inv;
            double t2 = (maxY - ly) * inv;
            if (t1 > t2) { double tmp = t1; t1 = t2; t2 = tmp; }
            tMin = Math.max(tMin, t1);
            tMax = Math.min(tMax, t2);
            if (tMin > tMax) return -1.0;
        }

        // Z slab
        if (Math.abs(ldz) < 1e-8) {
            if (lz < minZ || lz > maxZ) return -1.0;
        } else {
            double inv = 1.0 / ldz;
            double t1 = (minZ - lz) * inv;
            double t2 = (maxZ - lz) * inv;
            if (t1 > t2) { double tmp = t1; t1 = t2; t2 = tmp; }
            tMin = Math.max(tMin, t1);
            tMax = Math.min(tMax, t2);
            if (tMin > tMax) return -1.0;
        }

        return (tMax >= 0.0 && tMin <= maxDist) ? Math.max(0.0, tMin) : -1.0;
    }

    /**
     * Closest Euclidean distance from world point to the oriented screen panel box.
     */
    public static double distanceToPanel(BlockPos pos, Direction facing, boolean projector, ScreenStateData d, Vec3 worldPt) {
        if (d == null) return Double.MAX_VALUE;

        double px = worldPt.x - (pos.getX() + 0.5);
        double py = worldPt.y - (pos.getY() + 0.5);
        double pz = worldPt.z - (pos.getZ() + 0.5);

        double radY = Math.toRadians(-yRotDeg(facing));
        double cy = Math.cos(radY);
        double sy = Math.sin(radY);
        double ox1 = px * cy + pz * sy - d.offsetXBlocks();
        double oy1 = py - d.offsetYBlocks();
        double oz1 = -px * sy + pz * cy - d.offsetZBlocks();

        double lx = ox1, ly = oy1, lz = oz1;
        if (d.pitchDeg() != 0) {
            double radX = Math.toRadians(-d.pitchDeg());
            double cx = Math.cos(radX);
            double sx = Math.sin(radX);
            ly = oy1 * cx - oz1 * sx;
            lz = oy1 * sx + oz1 * cx;
        }

        double baseZ = projector ? 0.0 : -0.24;
        double halfW = d.widthBlocks() * 0.5 + 0.06;
        double halfH = d.heightBlocks() * 0.5 + 0.06;
        double dx = Math.max(0.0, Math.abs(lx) - halfW);
        double dy = Math.max(0.0, Math.abs(ly) - halfH);
        double dz = Math.max(0.0, Math.abs(lz - baseZ) - 0.06);
        return Math.sqrt(dx * dx + dy * dy + dz * dz);
    }
}
"""

# 4. MediaScreenBlock (Thin Wall Frame / Cinema Projector)
FILES["com/thenest/screens/common/MediaScreenBlock.java"] = """package com.thenest.screens.common;

import com.thenest.screens.ModContent;
import com.thenest.screens.net.OpenScreenGuiPayload;
import com.thenest.lib.net.NestNet;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.EntityBlock;
import net.minecraft.world.level.block.Mirror;
import net.minecraft.world.level.block.Rotation;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.BlockEntityTicker;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.block.state.properties.EnumProperty;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.shapes.CollisionContext;
import net.minecraft.world.phys.shapes.VoxelShape;

public final class MediaScreenBlock extends Block implements EntityBlock {
    public static final EnumProperty<Direction> FACING = BlockStateProperties.HORIZONTAL_FACING;

    private static final VoxelShape SHAPE_NORTH = Block.box(0.5, 0.5, 12.0, 15.5, 15.5, 16.0);
    private static final VoxelShape SHAPE_SOUTH = Block.box(0.5, 0.5, 0.0, 15.5, 15.5, 4.0);
    private static final VoxelShape SHAPE_WEST = Block.box(12.0, 0.5, 0.5, 16.0, 15.5, 15.5);
    private static final VoxelShape SHAPE_EAST = Block.box(0.0, 0.5, 0.5, 4.0, 15.5, 15.5);

    private static final VoxelShape PROJECTOR_SHAPE = Block.box(3.0, 0.0, 3.0, 13.0, 6.0, 13.0);

    private final boolean projector;

    public MediaScreenBlock(Properties properties, boolean projector) {
        super(properties);
        this.projector = projector;
        this.registerDefaultState(this.stateDefinition.any().setValue(FACING, Direction.NORTH));
    }

    public boolean isProjector() {
        return projector;
    }

    @Override
    protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> builder) {
        builder.add(FACING);
    }

    @Override
    public BlockState getStateForPlacement(BlockPlaceContext ctx) {
        return this.defaultBlockState().setValue(FACING, ctx.getHorizontalDirection().getOpposite());
    }

    @Override
    protected BlockState rotate(BlockState state, Rotation rot) {
        return state.setValue(FACING, rot.rotate(state.getValue(FACING)));
    }

    @Override
    protected BlockState mirror(BlockState state, Mirror mirror) {
        return state.rotate(mirror.getRotation(state.getValue(FACING)));
    }

    @Override
    protected VoxelShape getShape(BlockState state, BlockGetter level, BlockPos pos, CollisionContext ctx) {
        if (projector) return PROJECTOR_SHAPE;
        return switch (state.getValue(FACING)) {
            case SOUTH -> SHAPE_SOUTH;
            case WEST -> SHAPE_WEST;
            case EAST -> SHAPE_EAST;
            default -> SHAPE_NORTH;
        };
    }

    @Override
    public BlockEntity newBlockEntity(BlockPos pos, BlockState state) {
        ScreenBlockEntity be = new ScreenBlockEntity(pos, state);
        if (projector) {
            be.applyProjectorDefaults();
        }
        return be;
    }

    @Override
    public void setPlacedBy(Level level, BlockPos pos, BlockState state, LivingEntity placer, ItemStack stack) {
        super.setPlacedBy(level, pos, state, placer, stack);
        if (!level.isClientSide() && placer instanceof ServerPlayer sp) {
            if (level.getBlockEntity(pos) instanceof ScreenBlockEntity be) {
                be.setOwner(sp.getUUID().toString(), sp.getGameProfile().name());
            }
        }
    }

    @Override
    public <T extends BlockEntity> BlockEntityTicker<T> getTicker(Level level, BlockState state, BlockEntityType<T> type) {
        if (level.isClientSide() || type != ModContent.SCREEN_BE.get()) {
            return null;
        }
        return (lvl, pos, st, be) -> {
            if (be instanceof ScreenBlockEntity sbe) {
                sbe.serverTick(lvl);
            }
        };
    }

    @Override
    protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hit) {
        if (level.isClientSide()) {
            return InteractionResult.SUCCESS;
        }
        if (!(player instanceof ServerPlayer sp) || !(level.getBlockEntity(pos) instanceof ScreenBlockEntity be)) {
            return InteractionResult.PASS;
        }
        if (!be.canInteract(sp)) {
            sp.sendSystemMessage(Component.literal("§c[NestScreens] Locked by " + be.getOwnerName() + "."));
            return InteractionResult.CONSUME;
        }
        if (sp.isShiftKeyDown()) {
            if (!be.getUrl().isEmpty()) {
                be.togglePlayPause(sp);
                sp.sendSystemMessage(Component.literal(be.isPaused() ? "§e[NestScreens] Paused." : "§a[NestScreens] Playing."));
            } else {
                NestNet.sendToPlayer(sp, new OpenScreenGuiPayload(pos, be.snapshot()));
            }
        } else {
            NestNet.sendToPlayer(sp, new OpenScreenGuiPayload(pos, be.snapshot()));
        }
        return InteractionResult.CONSUME;
    }

    @Override
    protected InteractionResult useItemOn(ItemStack stack, BlockState state, Level level, BlockPos pos,
                                          Player player, InteractionHand hand, BlockHitResult hit) {
        if (stack.is(ModContent.MEDIA_REMOTE_ITEM.get())) {
            // Let MediaRemoteItem handle binding on Shift+RightClick or open remote on normal click
            return InteractionResult.TRY_WITH_EMPTY_HAND;
        }
        return super.useItemOn(stack, state, level, pos, player, hand, hit);
    }

    @Override
    protected float getDestroyProgress(BlockState state, Player player, BlockGetter level, BlockPos pos) {
        if (level.getBlockEntity(pos) instanceof ScreenBlockEntity be && !be.canInteract(player)) {
            return 0.0f;
        }
        return super.getDestroyProgress(state, player, level, pos);
    }
}
"""

# 5. ScreenBlockEntity (Authoritative Sync & Zero-Idle-Cost Timing)
FILES["com/thenest/screens/common/ScreenBlockEntity.java"] = """package com.thenest.screens.common;

import com.thenest.lib.net.NestNet;
import com.thenest.lib.util.NestMath;
import com.thenest.screens.ModContent;
import com.thenest.screens.net.SyncScreenPayload;
import net.minecraft.core.BlockPos;
import net.minecraft.core.HolderLookup;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.protocol.Packet;
import net.minecraft.network.protocol.game.ClientGamePacketListener;
import net.minecraft.network.protocol.game.ClientboundBlockEntityDataPacket;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;

public final class ScreenBlockEntity extends BlockEntity {
    private String url = "";
    private int width10 = 30;      // 3.0 blocks wide
    private int height10 = 17;     // 1.7 blocks tall (16:9)
    private int offsetX10 = 0;
    private int offsetY10 = 5;     // centered cleanly above block
    private int offsetZ10 = 0;
    private int pitchDeg = 0;
    private int volume = 75;
    private int minDist = 6;
    private int maxDist = 36;
    private int brightness = 100;
    private int fitMode = NestMath.FIT_CONTAIN;

    private boolean emissive = true;
    private boolean doubleSided = false;
    private boolean loop = true;
    private boolean muted = false;
    private boolean playing = false;
    private boolean paused = false;
    private boolean flipY = false;
    private boolean locked = false;

    private String ownerUuid = "";
    private String ownerName = "";

    private long positionMs = 0L;
    private long durationMs = 0L;
    private long playAnchorWallMs = 0L;
    private long stateSeq = 1L;
    private int tickCounter = 0;

    public ScreenBlockEntity(BlockPos pos, BlockState state) {
        super(ModContent.SCREEN_BE.get(), pos, state);
    }

    public void applyProjectorDefaults() {
        this.width10 = 60;   // 6.0 blocks
        this.height10 = 34;  // 3.4 blocks (~16:9 cinema throw)
        this.offsetY10 = 18;
        this.offsetZ10 = 25; // throws 2.5 blocks in front of projector
        this.maxDist = 48;
    }

    public String getUrl() { return url; }
    public String getOwnerName() { return ownerName.isEmpty() ? "Player" : ownerName; }
    public boolean isPaused() { return paused; }

    public void setOwner(String uuid, String name) {
        this.ownerUuid = uuid == null ? "" : uuid;
        this.ownerName = name == null ? "" : name;
        setChanged();
    }

    public boolean canInteract(Player player) {
        if (!locked || ownerUuid.isEmpty()) return true;
        if (player == null) return false;
        if (ownerUuid.equals(player.getUUID().toString())) return true;
        if (player instanceof ServerPlayer sp) {
            MinecraftServer srv = sp.level().getServer();
            if (srv != null && (srv.getPlayerList().isOp(sp.nameAndId())
                    || srv.isSingleplayerOwner(sp.nameAndId())
                    || sp.canUseGameMasterBlocks())) {
                return true;
            }
        }
        return false;
    }

    public long currentPositionMs() {
        if (!playing || paused || playAnchorWallMs <= 0L) {
            return Math.max(0L, positionMs);
        }
        long elapsed = Math.max(0L, System.currentTimeMillis() - playAnchorWallMs);
        long total = positionMs + elapsed;
        if (durationMs > 0L) {
            if (loop) {
                return total % durationMs;
            }
            return Math.min(total, durationMs);
        }
        return total;
    }

    public void togglePlayPause(Player actor) {
        if (url.isEmpty()) return;
        if (!playing) {
            playing = true;
            paused = false;
            positionMs = 0L;
            playAnchorWallMs = System.currentTimeMillis();
        } else if (paused) {
            paused = false;
            playAnchorWallMs = System.currentTimeMillis();
        } else {
            positionMs = currentPositionMs();
            paused = true;
            playAnchorWallMs = 0L;
        }
        bumpAndBroadcast();
    }

    public void applyServerAction(String action, String strArg, int intArg, ScreenStateData settings) {
        switch (action) {
            case "play" -> {
                if (!url.isEmpty()) {
                    if (!playing) {
                        playing = true;
                        paused = false;
                        positionMs = 0L;
                    } else if (paused) {
                        paused = false;
                    }
                    playAnchorWallMs = System.currentTimeMillis();
                }
            }
            case "pause" -> {
                if (playing && !paused) {
                    positionMs = currentPositionMs();
                    paused = true;
                    playAnchorWallMs = 0L;
                }
            }
            case "toggle" -> {
                if (!url.isEmpty()) {
                    if (!playing || paused) {
                        playing = true;
                        paused = false;
                        playAnchorWallMs = System.currentTimeMillis();
                    } else {
                        positionMs = currentPositionMs();
                        paused = true;
                        playAnchorWallMs = 0L;
                    }
                }
            }
            case "stop" -> {
                playing = false;
                paused = false;
                positionMs = 0L;
                playAnchorWallMs = 0L;
            }
            case "seek" -> {
                long target = Math.max(0L, intArg * 1000L);
                if (durationMs > 0L) {
                    target = Math.min(target, durationMs);
                }
                positionMs = target;
                if (playing && !paused) {
                    playAnchorWallMs = System.currentTimeMillis();
                }
            }
            case "load", "apply_all" -> {
                if (settings != null) {
                    String cleanUrl = settings.url() == null ? "" : settings.url().trim();
                    boolean urlChanged = !cleanUrl.equals(this.url);
                    boolean forceStart = "load".equals(action);
                    this.url = cleanUrl;
                    this.width10 = NestMath.clamp(settings.width10(), 5, 160);
                    this.height10 = NestMath.clamp(settings.height10(), 5, 90);
                    this.offsetX10 = NestMath.clamp(settings.offsetX10(), -80, 80);
                    this.offsetY10 = NestMath.clamp(settings.offsetY10(), -80, 80);
                    this.offsetZ10 = NestMath.clamp(settings.offsetZ10(), -80, 80);
                    this.pitchDeg = NestMath.clamp(settings.pitchDeg(), -90, 90);
                    this.volume = NestMath.clamp(settings.volume(), 0, 100);
                    this.minDist = NestMath.clamp(settings.minDist(), 2, 48);
                    this.maxDist = NestMath.clamp(settings.maxDist(), Math.max(4, this.minDist + 2), 96);
                    this.brightness = NestMath.clamp(settings.brightness(), 10, 100);
                    this.fitMode = NestMath.clamp(settings.fitMode(), 0, 2);
                    this.emissive = settings.emissive();
                    this.doubleSided = settings.doubleSided();
                    this.loop = settings.loop();
                    this.muted = settings.muted();
                    this.flipY = settings.flipY();
                    this.locked = settings.locked();

                    if (urlChanged || forceStart) {
                        if (urlChanged) this.durationMs = 0L;
                        this.positionMs = 0L;
                        if (this.url.isEmpty()) {
                            this.playing = false;
                            this.paused = false;
                            this.playAnchorWallMs = 0L;
                        } else {
                            this.playing = true;
                            this.paused = false;
                            this.playAnchorWallMs = System.currentTimeMillis();
                        }
                    }
                }
            }
            default -> {
                return;
            }
        }
        bumpAndBroadcast();
    }

    public void updateReportedDuration(long durMs, String reportedUrl) {
        if (durMs > 0L && reportedUrl != null && reportedUrl.equals(this.url) && this.durationMs != durMs) {
            this.durationMs = durMs;
            setChanged();
            broadcastSync();
        }
    }

    public void serverTick(Level level) {
        if (!playing || paused || durationMs <= 0L) return;
        if ((++tickCounter % 20) != 0) return;

        long elapsed = System.currentTimeMillis() - playAnchorWallMs;
        long total = positionMs + Math.max(0L, elapsed);
        if (total >= durationMs) {
            if (loop) {
                positionMs = total % durationMs;
                playAnchorWallMs = System.currentTimeMillis();
            } else {
                positionMs = durationMs;
                paused = true;
                playAnchorWallMs = 0L;
            }
            bumpAndBroadcast();
        }
    }

    private void bumpAndBroadcast() {
        this.stateSeq++;
        setChanged();
        if (level instanceof ServerLevel sl) {
            sl.sendBlockUpdated(worldPosition, getBlockState(), getBlockState(), 3);
        }
        broadcastSync();
    }

    private void broadcastSync() {
        if (level instanceof ServerLevel sl) {
            NestNet.sendToTrackingChunk(sl, worldPosition, new SyncScreenPayload(worldPosition, snapshot()));
        }
    }

    public ScreenStateData snapshot() {
        return new ScreenStateData(
                url, width10, height10, offsetX10, offsetY10, offsetZ10, pitchDeg,
                volume, minDist, maxDist, brightness, fitMode,
                emissive, doubleSided, loop, muted, playing, paused, flipY, locked,
                ownerUuid, ownerName, currentPositionMs(), durationMs, stateSeq
        );
    }

    public void applyClientSync(ScreenStateData d) {
        this.url = d.url();
        this.width10 = d.width10();
        this.height10 = d.height10();
        this.offsetX10 = d.offsetX10();
        this.offsetY10 = d.offsetY10();
        this.offsetZ10 = d.offsetZ10();
        this.pitchDeg = d.pitchDeg();
        this.volume = d.volume();
        this.minDist = d.minDist();
        this.maxDist = d.maxDist();
        this.brightness = d.brightness();
        this.fitMode = d.fitMode();
        this.emissive = d.emissive();
        this.doubleSided = d.doubleSided();
        this.loop = d.loop();
        this.muted = d.muted();
        this.playing = d.playing();
        this.paused = d.paused();
        this.flipY = d.flipY();
        this.locked = d.locked();
        this.ownerUuid = d.ownerUuid();
        this.ownerName = d.ownerName();
        this.positionMs = d.positionMs();
        this.durationMs = d.durationMs();
        this.stateSeq = d.stateSeq();
        this.playAnchorWallMs = (playing && !paused) ? System.currentTimeMillis() : 0L;

        if (level != null && level.isClientSide()) {
            com.thenest.screens.client.ClientMediaManager.onScreenUpdated(worldPosition, this);
        }
    }

    @Override
    public void setRemoved() {
        super.setRemoved();
        if (level != null && level.isClientSide()) {
            com.thenest.screens.client.ClientMediaManager.removeScreen(worldPosition);
        }
    }

    @Override
    protected void saveAdditional(ValueOutput out) {
        super.saveAdditional(out);
        out.putString("Url", url);
        out.putInt("W10", width10);
        out.putInt("H10", height10);
        out.putInt("OX10", offsetX10);
        out.putInt("OY10", offsetY10);
        out.putInt("OZ10", offsetZ10);
        out.putInt("Pitch", pitchDeg);
        out.putInt("Vol", volume);
        out.putInt("MinD", minDist);
        out.putInt("MaxD", maxDist);
        out.putInt("Bright", brightness);
        out.putInt("Fit", fitMode);
        out.putBoolean("Emissive", emissive);
        out.putBoolean("Double", doubleSided);
        out.putBoolean("Loop", loop);
        out.putBoolean("Muted", muted);
        out.putBoolean("Playing", playing);
        out.putBoolean("Paused", paused);
        out.putBoolean("FlipY", flipY);
        out.putBoolean("Locked", locked);
        out.putString("OwnerUuid", ownerUuid);
        out.putString("OwnerName", ownerName);
        out.putLong("PosMs", currentPositionMs());
        out.putLong("DurMs", durationMs);
        out.putLong("Seq", stateSeq);
    }

    @Override
    protected void loadAdditional(ValueInput in) {
        super.loadAdditional(in);
        this.url = in.getStringOr("Url", "");
        this.width10 = NestMath.clamp(in.getIntOr("W10", 30), 5, 160);
        this.height10 = NestMath.clamp(in.getIntOr("H10", 17), 5, 90);
        this.offsetX10 = NestMath.clamp(in.getIntOr("OX10", 0), -80, 80);
        this.offsetY10 = NestMath.clamp(in.getIntOr("OY10", 5), -80, 80);
        this.offsetZ10 = NestMath.clamp(in.getIntOr("OZ10", 0), -80, 80);
        this.pitchDeg = NestMath.clamp(in.getIntOr("Pitch", 0), -90, 90);
        this.volume = NestMath.clamp(in.getIntOr("Vol", 75), 0, 100);
        this.minDist = NestMath.clamp(in.getIntOr("MinD", 6), 2, 48);
        this.maxDist = NestMath.clamp(in.getIntOr("MaxD", 36), 4, 96);
        this.brightness = NestMath.clamp(in.getIntOr("Bright", 100), 10, 100);
        this.fitMode = NestMath.clamp(in.getIntOr("Fit", NestMath.FIT_CONTAIN), 0, 2);
        this.emissive = in.getBooleanOr("Emissive", true);
        this.doubleSided = in.getBooleanOr("Double", false);
        this.loop = in.getBooleanOr("Loop", true);
        this.muted = in.getBooleanOr("Muted", false);
        this.playing = in.getBooleanOr("Playing", false);
        this.paused = in.getBooleanOr("Paused", false);
        this.flipY = in.getBooleanOr("FlipY", false);
        this.locked = in.getBooleanOr("Locked", false);
        this.ownerUuid = in.getStringOr("OwnerUuid", "");
        this.ownerName = in.getStringOr("OwnerName", "");
        this.positionMs = Math.max(0L, in.getLongOr("PosMs", 0L));
        this.durationMs = Math.max(0L, in.getLongOr("DurMs", 0L));
        this.stateSeq = Math.max(1L, in.getLongOr("Seq", 1L));
        this.playAnchorWallMs = (playing && !paused) ? System.currentTimeMillis() : 0L;

        if (level != null && level.isClientSide()) {
            com.thenest.screens.client.ClientMediaManager.onScreenUpdated(worldPosition, this);
        }
    }

    @Override
    public CompoundTag getUpdateTag(HolderLookup.Provider registries) {
        return saveWithoutMetadata(registries);
    }

    @Override
    public Packet<ClientGamePacketListener> getUpdatePacket() {
        return ClientboundBlockEntityDataPacket.create(this);
    }
}
"""

# 6. MediaRemoteItem
FILES["com/thenest/screens/common/MediaRemoteItem.java"] = """package com.thenest.screens.common;

import com.thenest.lib.net.NestNet;
import com.thenest.screens.net.OpenScreenGuiPayload;
import net.minecraft.core.BlockPos;
import net.minecraft.core.component.DataComponents;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.component.CustomData;
import net.minecraft.world.item.context.UseOnContext;
import net.minecraft.world.level.Level;

public final class MediaRemoteItem extends Item {
    public MediaRemoteItem(Properties props) {
        super(props);
    }

    @Override
    public InteractionResult useOn(UseOnContext ctx) {
        Level level = ctx.getLevel();
        BlockPos pos = ctx.getClickedPos();
        Player player = ctx.getPlayer();
        if (level.getBlockEntity(pos) instanceof ScreenBlockEntity be) {
            if (level.isClientSide()) return InteractionResult.SUCCESS;
            if (player instanceof ServerPlayer sp) {
                if (!be.canInteract(sp)) {
                    sp.sendSystemMessage(Component.literal("§c[NestScreens] Locked by " + be.getOwnerName() + "."));
                    return InteractionResult.CONSUME;
                }
                if (sp.isShiftKeyDown()) {
                    CustomData.update(DataComponents.CUSTOM_DATA, ctx.getItemInHand(), tag -> {
                        tag.putInt("ScreenX", pos.getX());
                        tag.putInt("ScreenY", pos.getY());
                        tag.putInt("ScreenZ", pos.getZ());
                        tag.putString("ScreenDim", level.dimension().identifier().toString());
                    });
                    sp.sendSystemMessage(Component.literal("§a[NestScreens] Remote paired to (" + pos.getX() + ", " + pos.getY() + ", " + pos.getZ() + ")."));
                } else {
                    NestNet.sendToPlayer(sp, new OpenScreenGuiPayload(pos, be.snapshot()));
                }
            }
            return InteractionResult.CONSUME;
        }
        return super.useOn(ctx);
    }

    @Override
    public InteractionResult use(Level level, Player player, InteractionHand hand) {
        if (level.isClientSide()) return InteractionResult.SUCCESS;
        ItemStack stack = player.getItemInHand(hand);
        CustomData cd = stack.get(DataComponents.CUSTOM_DATA);
        if (cd == null) {
            if (player instanceof ServerPlayer sp) {
                sp.sendSystemMessage(Component.literal("§7[NestScreens] Shift+Right-Click any screen block to pair this remote."));
            }
            return InteractionResult.PASS;
        }
        CompoundTag tag = cd.copyTag();
        if (!tag.contains("ScreenX")) return InteractionResult.PASS;
        String dim = tag.getStringOr("ScreenDim", "");
        if (!dim.equals(level.dimension().identifier().toString())) {
            player.sendSystemMessage(Component.literal("§c[NestScreens] Paired screen is in another dimension."));
            return InteractionResult.FAIL;
        }
        BlockPos pos = new BlockPos(tag.getIntOr("ScreenX", 0), tag.getIntOr("ScreenY", 0), tag.getIntOr("ScreenZ", 0));
        if (pos.distSqr(player.blockPosition()) > 64.0 * 64.0) {
            player.sendSystemMessage(Component.literal("§c[NestScreens] Out of remote range (>64 blocks)."));
            return InteractionResult.FAIL;
        }
        if (level.getBlockEntity(pos) instanceof ScreenBlockEntity be && player instanceof ServerPlayer sp) {
            if (!be.canInteract(sp)) {
                sp.sendSystemMessage(Component.literal("§c[NestScreens] Screen is locked."));
                return InteractionResult.FAIL;
            }
            if (sp.isShiftKeyDown()) {
                be.togglePlayPause(sp);
                sp.sendSystemMessage(Component.literal(be.isPaused() ? "§e[NestScreens] Paused." : "§a[NestScreens] Playing."));
            } else {
                NestNet.sendToPlayer(sp, new OpenScreenGuiPayload(pos, be.snapshot()));
            }
            return InteractionResult.CONSUME;
        }
        player.sendSystemMessage(Component.literal("§c[NestScreens] Paired screen was moved or removed."));
        return InteractionResult.FAIL;
    }
}
"""

# 7. Network Payloads
FILES["com/thenest/screens/net/OpenScreenGuiPayload.java"] = """package com.thenest.screens.net;

import com.thenest.screens.NestScreensMod;
import com.thenest.screens.common.ScreenStateData;
import io.netty.buffer.ByteBuf;
import net.minecraft.core.BlockPos;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;
import net.neoforged.fml.loading.FMLEnvironment;
import net.neoforged.neoforge.network.handling.IPayloadContext;
import net.neoforged.neoforge.network.registration.PayloadRegistrar;

public record OpenScreenGuiPayload(BlockPos pos, ScreenStateData state) implements CustomPacketPayload {
    public static final Type<OpenScreenGuiPayload> TYPE =
            new Type<>(Identifier.fromNamespaceAndPath(NestScreensMod.MODID, "open_gui"));

    public static final StreamCodec<ByteBuf, OpenScreenGuiPayload> CODEC = StreamCodec.composite(
            BlockPos.STREAM_CODEC, OpenScreenGuiPayload::pos,
            ScreenStateData.STREAM_CODEC, OpenScreenGuiPayload::state,
            OpenScreenGuiPayload::new
    );

    @Override
    public Type<? extends CustomPacketPayload> type() {
        return TYPE;
    }

    public static void registerInto(PayloadRegistrar reg) {
        reg.playToClient(TYPE, CODEC, OpenScreenGuiPayload::handleClient);
    }

    private static void handleClient(OpenScreenGuiPayload payload, IPayloadContext ctx) {
        if (!FMLEnvironment.getDist().isClient()) return;
        ctx.enqueueWork(() -> com.thenest.screens.client.NestScreensClient.openScreenGui(payload.pos(), payload.state()));
    }
}
"""

FILES["com/thenest/screens/net/SyncScreenPayload.java"] = """package com.thenest.screens.net;

import com.thenest.screens.NestScreensMod;
import com.thenest.screens.common.ScreenBlockEntity;
import com.thenest.screens.common.ScreenStateData;
import io.netty.buffer.ByteBuf;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;
import net.neoforged.fml.loading.FMLEnvironment;
import net.neoforged.neoforge.network.handling.IPayloadContext;
import net.neoforged.neoforge.network.registration.PayloadRegistrar;

public record SyncScreenPayload(BlockPos pos, ScreenStateData state) implements CustomPacketPayload {
    public static final Type<SyncScreenPayload> TYPE =
            new Type<>(Identifier.fromNamespaceAndPath(NestScreensMod.MODID, "sync_screen"));

    public static final StreamCodec<ByteBuf, SyncScreenPayload> CODEC = StreamCodec.composite(
            BlockPos.STREAM_CODEC, SyncScreenPayload::pos,
            ScreenStateData.STREAM_CODEC, SyncScreenPayload::state,
            SyncScreenPayload::new
    );

    @Override
    public Type<? extends CustomPacketPayload> type() {
        return TYPE;
    }

    public static void registerInto(PayloadRegistrar reg) {
        reg.playToClient(TYPE, CODEC, SyncScreenPayload::handleClient);
    }

    private static void handleClient(SyncScreenPayload payload, IPayloadContext ctx) {
        if (!FMLEnvironment.getDist().isClient()) return;
        ctx.enqueueWork(() -> com.thenest.screens.client.NestScreensClient.onSyncPacket(payload.pos(), payload.state()));
    }
}
"""

FILES["com/thenest/screens/net/ScreenActionPayload.java"] = """package com.thenest.screens.net;

import com.thenest.lib.net.NestNet;
import com.thenest.screens.NestScreensMod;
import com.thenest.screens.common.ScreenBlockEntity;
import com.thenest.screens.common.ScreenStateData;
import io.netty.buffer.ByteBuf;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerPlayer;
import net.neoforged.neoforge.network.handling.IPayloadContext;
import net.neoforged.neoforge.network.registration.PayloadRegistrar;

public record ScreenActionPayload(BlockPos pos, String action, int intArg, ScreenStateData settings)
        implements CustomPacketPayload {
    public static final Type<ScreenActionPayload> TYPE =
            new Type<>(Identifier.fromNamespaceAndPath(NestScreensMod.MODID, "screen_action"));

    public static final StreamCodec<ByteBuf, ScreenActionPayload> CODEC = StreamCodec.composite(
            BlockPos.STREAM_CODEC, ScreenActionPayload::pos,
            NestNet.boundedUtf8(32), ScreenActionPayload::action,
            ByteBufCodecs.VAR_INT, ScreenActionPayload::intArg,
            ScreenStateData.STREAM_CODEC, ScreenActionPayload::settings,
            ScreenActionPayload::new
    );

    @Override
    public Type<? extends CustomPacketPayload> type() {
        return TYPE;
    }

    public static void registerInto(PayloadRegistrar reg) {
        reg.playToServer(TYPE, CODEC, ScreenActionPayload::handleServer);
    }

    private static void handleServer(ScreenActionPayload payload, IPayloadContext ctx) {
        if (!(ctx.player() instanceof ServerPlayer sp)) return;
        ctx.enqueueWork(() -> {
            BlockPos p = payload.pos();
            if (p.distSqr(sp.blockPosition()) > 72.0 * 72.0) return;
            if (!sp.level().isLoaded(p)) return;
            if (sp.level().getBlockEntity(p) instanceof ScreenBlockEntity be) {
                if (!be.canInteract(sp)) {
                    sp.sendSystemMessage(Component.literal("§c[NestScreens] Screen is locked by " + be.getOwnerName() + "."));
                    return;
                }
                be.applyServerAction(payload.action(), "", payload.intArg(), payload.settings());
            }
        });
    }
}
"""

FILES["com/thenest/screens/net/ScreenInteractPayload.java"] = """package com.thenest.screens.net;

import com.thenest.lib.net.NestNet;
import com.thenest.screens.ModContent;
import com.thenest.screens.NestScreensMod;
import com.thenest.screens.common.MediaScreenBlock;
import com.thenest.screens.common.ScreenBlockEntity;
import com.thenest.screens.common.ScreenGeometry;
import io.netty.buffer.ByteBuf;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.component.DataComponents;
import net.minecraft.network.chat.Component;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.component.CustomData;
import net.minecraft.world.level.block.state.BlockState;
import net.neoforged.neoforge.network.handling.IPayloadContext;
import net.neoforged.neoforge.network.registration.PayloadRegistrar;

public record ScreenInteractPayload(BlockPos pos, boolean sneaking) implements CustomPacketPayload {
    public static final Type<ScreenInteractPayload> TYPE =
            new Type<>(Identifier.fromNamespaceAndPath(NestScreensMod.MODID, "screen_interact"));

    public static final StreamCodec<ByteBuf, ScreenInteractPayload> CODEC = StreamCodec.composite(
            BlockPos.STREAM_CODEC, ScreenInteractPayload::pos,
            ByteBufCodecs.BOOL, ScreenInteractPayload::sneaking,
            ScreenInteractPayload::new
    );

    @Override
    public Type<? extends CustomPacketPayload> type() {
        return TYPE;
    }

    public static void registerInto(PayloadRegistrar reg) {
        reg.playToServer(TYPE, CODEC, ScreenInteractPayload::handleServer);
    }

    private static void handleServer(ScreenInteractPayload payload, IPayloadContext ctx) {
        if (!(ctx.player() instanceof ServerPlayer sp)) return;
        ctx.enqueueWork(() -> {
            BlockPos p = payload.pos();
            if (!sp.level().isLoaded(p)) return;
            if (!(sp.level().getBlockEntity(p) instanceof ScreenBlockEntity be)) return;

            BlockState bs = sp.level().getBlockState(p);
            Direction facing = bs.hasProperty(MediaScreenBlock.FACING) ? bs.getValue(MediaScreenBlock.FACING) : Direction.NORTH;
            boolean projector = (bs.getBlock() instanceof MediaScreenBlock msb) && msb.isProjector();
            double dist = ScreenGeometry.distanceToPanel(p, facing, projector, be.snapshot(), sp.getEyePosition());
            if (dist > sp.blockInteractionRange() + 2.5) return;

            if (!be.canInteract(sp)) {
                sp.sendSystemMessage(Component.literal("§c[NestScreens] Locked by " + be.getOwnerName() + "."));
                return;
            }

            ItemStack main = sp.getItemInHand(InteractionHand.MAIN_HAND);
            if (main.is(ModContent.MEDIA_REMOTE_ITEM.get())) {
                if (payload.sneaking()) {
                    CustomData.update(DataComponents.CUSTOM_DATA, main, tag -> {
                        tag.putInt("ScreenX", p.getX());
                        tag.putInt("ScreenY", p.getY());
                        tag.putInt("ScreenZ", p.getZ());
                        tag.putString("ScreenDim", sp.level().dimension().identifier().toString());
                    });
                    sp.sendSystemMessage(Component.literal("§a[NestScreens] Remote paired to (" + p.getX() + ", " + p.getY() + ", " + p.getZ() + ")."));
                } else {
                    NestNet.sendToPlayer(sp, new OpenScreenGuiPayload(p, be.snapshot()));
                }
                return;
            }

            if (payload.sneaking()) {
                if (!be.getUrl().isEmpty()) {
                    be.togglePlayPause(sp);
                    sp.sendSystemMessage(Component.literal(be.isPaused() ? "§e[NestScreens] Paused." : "§a[NestScreens] Playing."));
                } else {
                    NestNet.sendToPlayer(sp, new OpenScreenGuiPayload(p, be.snapshot()));
                }
            } else {
                NestNet.sendToPlayer(sp, new OpenScreenGuiPayload(p, be.snapshot()));
            }
        });
    }
}
"""

FILES["com/thenest/screens/net/ReportDurationPayload.java"] = """package com.thenest.screens.net;

import com.thenest.lib.net.NestNet;
import com.thenest.lib.util.NestUrlUtil;
import com.thenest.screens.NestScreensMod;
import com.thenest.screens.common.ScreenBlockEntity;
import io.netty.buffer.ByteBuf;
import net.minecraft.core.BlockPos;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerPlayer;
import net.neoforged.neoforge.network.handling.IPayloadContext;
import net.neoforged.neoforge.network.registration.PayloadRegistrar;

public record ReportDurationPayload(BlockPos pos, long durationMs, String url) implements CustomPacketPayload {
    public static final Type<ReportDurationPayload> TYPE =
            new Type<>(Identifier.fromNamespaceAndPath(NestScreensMod.MODID, "report_duration"));

    public static final StreamCodec<ByteBuf, ReportDurationPayload> CODEC = StreamCodec.composite(
            BlockPos.STREAM_CODEC, ReportDurationPayload::pos,
            ByteBufCodecs.VAR_LONG, ReportDurationPayload::durationMs,
            NestNet.boundedUtf8(NestUrlUtil.MAX_URL_LENGTH), ReportDurationPayload::url,
            ReportDurationPayload::new
    );

    @Override
    public Type<? extends CustomPacketPayload> type() {
        return TYPE;
    }

    public static void registerInto(PayloadRegistrar reg) {
        reg.playToServer(TYPE, CODEC, ReportDurationPayload::handleServer);
    }

    private static void handleServer(ReportDurationPayload payload, IPayloadContext ctx) {
        if (!(ctx.player() instanceof ServerPlayer sp)) return;
        ctx.enqueueWork(() -> {
            if (payload.durationMs() <= 0L || payload.durationMs() > 86_400_000L) return;
            if (sp.level().isLoaded(payload.pos())
                    && sp.level().getBlockEntity(payload.pos()) instanceof ScreenBlockEntity be) {
                be.updateReportedDuration(payload.durationMs(), payload.url());
            }
        });
    }
}
"""

# 8. Client Config & Bootstrap
FILES["com/thenest/screens/client/NestScreensClient.java"] = """package com.thenest.screens.client;

import com.thenest.lib.client.NestClientNet;
import com.thenest.lib.util.NestConfig;
import com.thenest.screens.ModContent;
import com.thenest.screens.common.ScreenBlockEntity;
import com.thenest.screens.common.ScreenStateData;
import com.thenest.screens.net.ScreenInteractPayload;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.client.event.ClientPlayerNetworkEvent;
import net.neoforged.neoforge.client.event.ClientTickEvent;
import net.neoforged.neoforge.client.event.EntityRenderersEvent;
import net.neoforged.neoforge.client.event.InputEvent;
import net.neoforged.neoforge.common.NeoForge;

public final class NestScreensClient {
    public static int maxConcurrentPlayers = 4;
    public static int activeRangeBlocks = 48;
    public static int idleUnloadMs = 6000;
    public static int maxResolutionCap = 720;
    public static int maxVideoFps = 30;
    public static boolean allowLocalUrls = true;
    public static boolean clientGlobalMute = false;
    private static volatile Thread renderThread;

    private NestScreensClient() {}

    public static void captureRenderThread() {
        if (renderThread == null) {
            renderThread = Thread.currentThread();
        }
    }

    public static Thread getRenderThread() {
        return renderThread;
    }

    public static void init(IEventBus modBus) {
        NestConfig cfg = new NestConfig("nest_screens-client.properties")
                .def("maxConcurrentPlayers", 4)
                .def("activeRangeBlocks", 48)
                .def("idleUnloadSeconds", 6)
                .def("maxResolutionCap", 720)
                .def("maxVideoFps", 30)
                .def("allowLocalUrls", true)
                .def("clientGlobalMute", false);
        cfg.loadOrCreate("The Nest Screens Client Optimization Settings");
        maxConcurrentPlayers = cfg.getInt("maxConcurrentPlayers", 4, 1, 16);
        activeRangeBlocks = cfg.getInt("activeRangeBlocks", 48, 12, 128);
        idleUnloadMs = cfg.getInt("idleUnloadSeconds", 6, 2, 60) * 1000;
        maxResolutionCap = cfg.getInt("maxResolutionCap", 720, 240, 1080);
        maxVideoFps = cfg.getInt("maxVideoFps", 30, 10, 60);
        allowLocalUrls = cfg.getBool("allowLocalUrls", true);
        clientGlobalMute = cfg.getBool("clientGlobalMute", false);

        modBus.addListener(NestScreensClient::registerRenderers);
        NeoForge.EVENT_BUS.addListener(NestScreensClient::onClientTick);
        NeoForge.EVENT_BUS.addListener(NestScreensClient::onLoggingOut);
        NeoForge.EVENT_BUS.addListener(NestScreensClient::onInteractionKey);
        Runtime.getRuntime().addShutdownHook(new Thread(ClientMediaManager::releaseAll, "NestScreens-Shutdown"));
    }

    private static void registerRenderers(EntityRenderersEvent.RegisterRenderers event) {
        event.registerBlockEntityRenderer(ModContent.SCREEN_BE.get(), MediaScreenRenderer::new);
    }

    private static void onClientTick(ClientTickEvent.Post event) {
        ClientMediaManager.tickAll();
        ClientMediaManager.updateHoveredScreen();
    }

    private static void onInteractionKey(InputEvent.InteractionKeyMappingTriggered event) {
        if (!event.isUseItem()) return;
        Minecraft mc = Minecraft.getInstance();
        if ((mc.gui != null && mc.gui.screen() != null) || mc.level == null || mc.player == null) return;
        BlockPos hitPos = ClientMediaManager.pickCrosshairScreen(mc);
        if (hitPos != null) {
            NestClientNet.sendToServer(new ScreenInteractPayload(hitPos, mc.player.isShiftKeyDown()));
            event.setCanceled(true);
            event.setSwingHand(true);
        }
    }

    private static void onLoggingOut(ClientPlayerNetworkEvent.LoggingOut event) {
        ClientMediaManager.releaseAll();
    }

    public static void onSyncPacket(BlockPos pos, ScreenStateData data) {
        Minecraft mc = Minecraft.getInstance();
        if (mc.level != null && mc.level.getBlockEntity(pos) instanceof ScreenBlockEntity be) {
            be.applyClientSync(data);
        }
        if (mc.gui != null && mc.gui.screen() instanceof ScreenConfigScreen gui && gui.isForPos(pos)) {
            gui.refreshFromServer(data);
        }
    }

    public static void openScreenGui(BlockPos pos, ScreenStateData data) {
        Minecraft mc = Minecraft.getInstance();
        mc.setScreenAndShow(new ScreenConfigScreen(pos, data));
    }
}
"""

# 9. WaterMedia 3.0.3 Engine Bridge (YouTube/Twitch/Stream/Image/GIF + Spatial OpenAL + Zero-Copy GL)
FILES["com/thenest/screens/client/NestMediaSession.java"] = """package com.thenest.screens.client;

import com.thenest.lib.client.NestClientNet;
import com.thenest.screens.NestScreensMod;
import com.thenest.screens.common.ScreenStateData;
import com.thenest.screens.net.ReportDurationPayload;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.world.phys.Vec3;
import org.watermedia.api.player.MRL;
import org.watermedia.api.player.MediaPlayer;
import org.watermedia.api.player.PlayerAPI;
import org.watermedia.api.player.SFXEngine;
import org.watermedia.api.util.MediaQuality;

import java.util.concurrent.atomic.AtomicInteger;

public final class NestMediaSession {
    public enum Status { IDLE, TOOLS, LOADING, PLAYING, PAUSED, ENDED, ERROR }

    private final BlockPos pos;
    private final AtomicInteger loadGen = new AtomicInteger(0);

    private volatile Status status = Status.IDLE;
    private volatile String statusDetail = "";
    private volatile long currentPosMs = 0L;
    private volatile long durationMs = 0L;
    private volatile boolean running = false;
    private volatile boolean paused = false;
    private volatile boolean loop = true;
    private volatile int volume = 75;
    private volatile boolean muted = false;
    private volatile int minDist = 6;
    private volatile int maxDist = 36;
    private volatile double cx, cy, cz;
    private volatile String activeUrl = "";

    private volatile MediaPlayer player;
    private Thread workerThread;
    private volatile boolean reportedDuration = false;
    private volatile long pauseStartedMs = 0L;
    private MediaPlayer appliedPlayer;
    private boolean appliedLoop, appliedMuted, loggedError;
    private int appliedVolume = -1, appliedMinDist = -1, appliedMaxDist = -1;
    private double appliedCx = Double.NaN, appliedCy = Double.NaN, appliedCz = Double.NaN;

    public NestMediaSession(BlockPos pos) {
        this.pos = pos;
    }

    public Status status() { return status; }
    public String statusDetail() { return statusDetail; }
    public long positionMs() { return currentPosMs; }
    public long durationMs() { return durationMs; }

    public long textureId() {
        MediaPlayer mp = this.player;
        if (mp == null) return 0L;
        try {
            return mp.texture();
        } catch (Throwable t) {
            return 0L;
        }
    }

    public int mediaWidth() {
        MediaPlayer mp = this.player;
        return mp != null ? Math.max(0, mp.width()) : 0;
    }

    public int mediaHeight() {
        MediaPlayer mp = this.player;
        return mp != null ? Math.max(0, mp.height()) : 0;
    }

    public long pausedDurationMs() {
        return paused && pauseStartedMs > 0L ? (System.currentTimeMillis() - pauseStartedMs) : 0L;
    }

    public boolean seekTo(long targetMs) {
        MediaPlayer mp = this.player;
        if (mp == null) return false;
        try {
            if (mp.canPlay() && mp.canSeek()) {
                long clamped = Math.max(0L, targetMs);
                boolean ok = mp.seek(clamped);
                if (ok) this.currentPosMs = clamped;
                return ok;
            }
        } catch (Throwable ignored) {}
        return false;
    }

    public void updateRuntimeParams(ScreenStateData d, double x, double y, double z, Vec3 listenerPos) {
        this.cx = x;
        this.cy = y;
        this.cz = z;
        this.loop = d.loop();
        this.volume = d.volume();
        this.muted = d.muted() || NestScreensClient.clientGlobalMute;
        this.minDist = d.minDist();
        this.maxDist = d.maxDist();

        boolean wantPaused = d.paused();
        if (this.paused != wantPaused) {
            this.paused = wantPaused;
            this.pauseStartedMs = wantPaused ? System.currentTimeMillis() : 0L;
        }

        MediaPlayer mp = this.player;
        if (mp == null) return;

        try {
            boolean freshPlayer = (appliedPlayer != mp);
            if (freshPlayer || appliedLoop != this.loop) {
                mp.repeat(this.loop);
                appliedLoop = this.loop;
            }
            if (freshPlayer || appliedMuted != this.muted) {
                mp.mute(this.muted);
                appliedMuted = this.muted;
            }
            if (freshPlayer || appliedVolume != this.volume) {
                mp.volume(this.volume);
                appliedVolume = this.volume;
            }
            if (freshPlayer || appliedMinDist != this.minDist || appliedMaxDist != this.maxDist
                    || Math.abs(appliedCx - x) > 0.01 || Math.abs(appliedCy - y) > 0.01 || Math.abs(appliedCz - z) > 0.01) {
                mp.spatialAudio(new SFXEngine.SpatialAudio(
                        x, y, z,
                        Math.max(1.0f, (float) minDist),
                        Math.max((float) minDist + 2.0f, (float) maxDist),
                        1.0f, false, null
                ));
                appliedCx = x;
                appliedCy = y;
                appliedCz = z;
                appliedMinDist = this.minDist;
                appliedMaxDist = this.maxDist;
            }
            appliedPlayer = mp;

            if (mp.paused() != wantPaused && (mp.playing() || mp.paused())) {
                mp.pause(wantPaused);
            }

            long dur = mp.duration();
            if (dur > 0L) {
                this.durationMs = dur;
                if (!reportedDuration && !activeUrl.isEmpty()) {
                    reportedDuration = true;
                    NestClientNet.sendToServer(new ReportDurationPayload(pos, dur, activeUrl));
                }
            }
            long t = mp.time();
            if (t >= 0L) {
                this.currentPosMs = t;
            }

            MediaPlayer.Status st = mp.status();
            if (st != null) {
                switch (st) {
                    case PLAYING -> {
                        this.status = Status.PLAYING;
                        this.statusDetail = mp.live() ? "LIVE" : "";
                        this.loggedError = false;
                    }
                    case PAUSED -> {
                        this.status = Status.PAUSED;
                        this.statusDetail = "PAUSED";
                    }
                    case ENDED -> {
                        this.status = Status.ENDED;
                        this.statusDetail = "ENDED";
                    }
                    case ERROR -> {
                        this.status = Status.ERROR;
                        Throwable ex = mp.exception();
                        this.statusDetail = ex != null && ex.getMessage() != null ? ex.getMessage() : "Playback error";
                        if (!loggedError) {
                            loggedError = true;
                            NestScreensMod.LOGGER.warn("[NestScreens/WaterMedia] Playback error at {}: {}",
                                    pos.toShortString(), this.statusDetail, ex);
                        }
                    }
                    case WAITING, LOADING, BUFFERING -> {
                        this.status = Status.LOADING;
                        this.statusDetail = "Buffering...";
                    }
                    case STOPPED -> {
                        if (running) {
                            this.status = Status.IDLE;
                            this.statusDetail = "";
                        }
                    }
                }
            }
        } catch (Throwable ignored) {}
    }

    public synchronized void start(String cleanUrl, ScreenStateData data, long startPosMs) {
        stop();
        if (cleanUrl == null || cleanUrl.isEmpty()) return;

        int gen = loadGen.incrementAndGet();
        this.running = true;
        this.activeUrl = cleanUrl;
        this.paused = data.paused();
        this.pauseStartedMs = this.paused ? System.currentTimeMillis() : 0L;
        this.loop = data.loop();
        this.volume = data.volume();
        this.muted = data.muted() || NestScreensClient.clientGlobalMute;
        this.minDist = data.minDist();
        this.maxDist = data.maxDist();
        this.currentPosMs = Math.max(0L, startPosMs);
        this.durationMs = Math.max(0L, data.durationMs());
        this.reportedDuration = false;
        this.status = Status.LOADING;
        this.statusDetail = "Resolving...";

        int capH = computeScreenHeightCap(data);
        int capW = (int) Math.round(capH * (16.0 / 9.0));

        workerThread = new Thread(() -> runPipeline(gen, cleanUrl, startPosMs, capW, capH),
                "NestScreen-WM-" + pos.getX() + "_" + pos.getZ());
        workerThread.setDaemon(true);
        workerThread.start();
    }

    private int computeScreenHeightCap(ScreenStateData data) {
        int maxDim = Math.round(Math.max(data.widthBlocks(), data.heightBlocks()));
        int desired = maxDim <= 2 ? 480 : 720;
        return Math.min(desired, NestScreensClient.maxResolutionCap);
    }

    private void runPipeline(int gen, String cleanUrl, long startPosMs, int capW, int capH) {
        try {
            NestScreensMod.LOGGER.info("[NestScreens/WaterMedia] Loading {} -> {}", pos.toShortString(), cleanUrl);
            MRL mrl = PlayerAPI.mrl(cleanUrl);
            if (mrl.status() != MRL.Status.LOADED && mrl.status() != MRL.Status.FETCHING) {
                mrl = mrl.reload();
            }
            mrl.await(30_000L);
            if (!running || gen != loadGen.get()) return;

            if (mrl.status().failed() || mrl.source(0) == null) {
                Throwable ex = mrl.exception();
                String msg = ex != null && ex.getMessage() != null ? ex.getMessage() : ("MRL " + mrl.status());
                NestScreensMod.LOGGER.warn("[NestScreens/WaterMedia] MRL failed for {}: {}", cleanUrl, msg);
                this.status = Status.ERROR;
                this.statusDetail = msg.contains("HTTP ") ? msg.substring(msg.indexOf("HTTP "), Math.min(msg.length(), msg.indexOf("HTTP ") + 10)).trim()
                        : (mrl.status() == MRL.Status.FETCHING ? "Timed out" : "Unavailable");
                return;
            }

            Minecraft mc = Minecraft.getInstance();
            if (NestScreensClient.getRenderThread() == null) {
                mc.execute(NestScreensClient::captureRenderThread);
                for (int i = 0; i < 40 && NestScreensClient.getRenderThread() == null && running && gen == loadGen.get(); i++) {
                    Thread.sleep(25L);
                }
            }
            if (!running || gen != loadGen.get()) return;

            Thread rt = NestScreensClient.getRenderThread();
            if (rt == null) {
                this.status = Status.ERROR;
                this.statusDetail = "No render thread";
                return;
            }

            this.statusDetail = "Opening player...";
            MediaPlayer mp = PlayerAPI.player(
                    mrl,
                    () -> PlayerAPI.glEngine(rt, mc),
                    () -> {
                        try {
                            return PlayerAPI.alEngine(true);
                        } catch (Throwable alErr) {
                            NestScreensMod.LOGGER.warn("[NestScreens/WaterMedia] OpenAL unavailable (playing muted): {}", alErr.toString());
                            return null;
                        }
                    }
            );
            if (mp == null) {
                NestScreensMod.LOGGER.warn("[NestScreens/WaterMedia] Unsupported or unavailable player for {}", cleanUrl);
                this.status = Status.ERROR;
                this.statusDetail = "Unsupported media";
                return;
            }
            if (!running || gen != loadGen.get()) {
                try { mp.release(); } catch (Throwable ignored) {}
                return;
            }

            mp.scale(capW, capH);
            mp.quality(MediaQuality.of(capH));
            mp.repeat(this.loop);
            mp.mute(this.muted);
            mp.volume(this.volume);
            mp.spatialAudio(new SFXEngine.SpatialAudio(
                    cx, cy, cz,
                    Math.max(1.0f, (float) minDist),
                    Math.max((float) minDist + 2.0f, (float) maxDist),
                    1.0f, false, null
            ));
            this.appliedPlayer = mp;
            this.appliedLoop = this.loop;
            this.appliedMuted = this.muted;
            this.appliedVolume = this.volume;
            this.appliedCx = this.cx;
            this.appliedCy = this.cy;
            this.appliedCz = this.cz;
            this.appliedMinDist = this.minDist;
            this.appliedMaxDist = this.maxDist;
            this.loggedError = false;

            this.player = mp;
            boolean ok = this.paused ? mp.startPaused() : mp.start();
            if (!ok && running && gen == loadGen.get()) {
                this.status = Status.ERROR;
                this.statusDetail = "Start failed";
                return;
            }

            if (startPosMs > 1500L) {
                for (int i = 0; i < 60 && running && gen == loadGen.get(); i++) {
                    if (mp.canPlay() && mp.canSeek()) {
                        mp.seek(startPosMs);
                        break;
                    }
                    Thread.sleep(50L);
                }
            }
        } catch (Throwable t) {
            if (running && gen == loadGen.get()) {
                this.status = Status.ERROR;
                this.statusDetail = t.getMessage() != null ? t.getMessage() : "Load error";
                NestScreensMod.LOGGER.warn("[NestScreens/WaterMedia] Exception for {}: {}", cleanUrl, t.toString());
            }
        }
    }

    public synchronized void stop() {
        loadGen.incrementAndGet();
        running = false;
        activeUrl = "";
        Thread t = workerThread;
        workerThread = null;
        if (t != null && t.isAlive()) {
            t.interrupt();
        }
        MediaPlayer mp = this.player;
        this.player = null;
        if (mp != null) {
            try {
                mp.release();
            } catch (Throwable ignored) {}
        }
        status = Status.IDLE;
        statusDetail = "";
    }
}
"""

FILES["com/thenest/screens/client/ClientMediaManager.java"] = """package com.thenest.screens.client;

import com.thenest.lib.client.render.GlTextureSlot;
import com.thenest.lib.util.NestUrlUtil;
import com.thenest.screens.NestScreensMod;
import com.thenest.screens.common.MediaScreenBlock;
import com.thenest.screens.common.ScreenBlockEntity;
import com.thenest.screens.common.ScreenGeometry;
import com.thenest.screens.common.ScreenStateData;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.resources.Identifier;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;

public final class ClientMediaManager {
    private static final Map<BlockPos, ManagedScreen> SCREENS = new ConcurrentHashMap<>();
    private static final AtomicInteger TEX_SEQ = new AtomicInteger(1);
    private static volatile BlockPos hoveredScreenPos = null;

    private ClientMediaManager() {}

    public static BlockPos pickCrosshairScreen(Minecraft mc) {
        if (SCREENS.isEmpty() || mc == null || mc.player == null || mc.level == null) return null;
        Vec3 eye = mc.player.getEyePosition(1.0f);
        Vec3 dir = mc.player.getViewVector(1.0f);
        double reach = Math.max(4.5, mc.player.blockInteractionRange());

        BlockPos mcHitPos = null;
        double worldSolidDist = Double.POSITIVE_INFINITY;
        if (mc.hitResult != null && mc.hitResult.getType() == HitResult.Type.BLOCK
                && mc.hitResult instanceof BlockHitResult bhr) {
            mcHitPos = bhr.getBlockPos();
            worldSolidDist = bhr.getLocation().distanceTo(eye);
        }

        BlockPos bestPos = null;
        double bestDist = reach + 0.01;
        for (ManagedScreen ms : SCREENS.values()) {
            ScreenStateData d = ms.data;
            if (d == null) continue;
            if (!(mc.level.getBlockEntity(ms.pos) instanceof ScreenBlockEntity be) || be.isRemoved()) continue;
            double t = ScreenGeometry.raycastPanel(ms.pos, ms.facing, ms.projector, d, eye, dir, reach);
            if (t >= 0.0 && t < bestDist) {
                boolean sameBlock = ms.pos.equals(mcHitPos);
                if (sameBlock || t <= worldSolidDist + 0.08) {
                    bestDist = t;
                    bestPos = ms.pos;
                }
            }
        }
        return bestPos;
    }

    public static void updateHoveredScreen() {
        Minecraft mc = Minecraft.getInstance();
        hoveredScreenPos = (mc.gui == null || mc.gui.screen() == null) ? pickCrosshairScreen(mc) : null;
    }

    public static boolean isHovered(BlockPos pos) {
        BlockPos hp = hoveredScreenPos;
        return hp != null && hp.equals(pos);
    }

    public static ManagedScreen getOrCreate(BlockPos pos, ScreenBlockEntity be) {
        ManagedScreen ms = SCREENS.computeIfAbsent(pos.immutable(), ManagedScreen::new);
        if (be != null) {
            ms.updateData(be);
        }
        return ms;
    }

    public static ManagedScreen getExisting(BlockPos pos) {
        return SCREENS.get(pos);
    }

    public static void onScreenUpdated(BlockPos pos, ScreenBlockEntity be) {
        ManagedScreen ms = SCREENS.get(pos);
        if (ms != null && be != null) {
            ms.updateData(be);
        }
    }

    public static void removeScreen(BlockPos pos) {
        ManagedScreen ms = SCREENS.remove(pos);
        if (ms != null) {
            ms.releaseSessionAndTexture();
        }
    }

    public static void releaseAll() {
        for (ManagedScreen ms : SCREENS.values()) {
            ms.releaseSessionAndTexture();
        }
        SCREENS.clear();
    }

    public static void tickAll() {
        if (SCREENS.isEmpty()) return;
        Minecraft mc = Minecraft.getInstance();
        if (mc.level == null || mc.player == null) {
            releaseAll();
            return;
        }
        Vec3 cam = mc.player.getEyePosition();
        long now = System.currentTimeMillis();

        List<ManagedScreen> inRange = new ArrayList<>();
        Iterator<Map.Entry<BlockPos, ManagedScreen>> it = SCREENS.entrySet().iterator();
        while (it.hasNext()) {
            Map.Entry<BlockPos, ManagedScreen> e = it.next();
            ManagedScreen ms = e.getValue();
            if (!(mc.level.getBlockEntity(e.getKey()) instanceof ScreenBlockEntity be) || be.isRemoved()) {
                ms.releaseSessionAndTexture();
                it.remove();
                continue;
            }
            ScreenStateData d = ms.data;
            if (d == null || d.url().isEmpty() || !d.playing()) {
                ms.releaseSessionOnly();
                continue;
            }
            double distSq = ms.distanceSqToCenter(cam);
            double activeLimit = Math.max(NestScreensClient.activeRangeBlocks, d.maxDist() + 12.0);
            if (distSq <= activeLimit * activeLimit) {
                ms.lastDistSq = distSq;
                ms.lastInRangeMs = now;
                inRange.add(ms);
            } else if (now - ms.lastInRangeMs > NestScreensClient.idleUnloadMs) {
                ms.releaseSessionAndTexture();
            }
        }

        if (inRange.isEmpty()) return;
        inRange.sort(Comparator.comparingDouble(s -> s.lastDistSq));

        int budget = NestScreensClient.maxConcurrentPlayers;
        for (int i = 0; i < inRange.size(); i++) {
            ManagedScreen ms = inRange.get(i);
            if (i < budget) {
                ms.tickActive(cam);
            } else {
                ms.releaseSessionOnly();
            }
        }
    }

    public static final class ManagedScreen {
        public final BlockPos pos;
        public final GlTextureSlot glSlot;
        public final NestMediaSession session;

        private ScreenStateData data;
        private Direction facing = Direction.NORTH;
        private boolean projector = false;

        private String loadedUrl = "";
        private long loadedSeq = -1L;
        private long lastInRangeMs = System.currentTimeMillis();
        private double lastDistSq = 0.0;

        ManagedScreen(BlockPos pos) {
            this.pos = pos;
            Identifier texId = Identifier.fromNamespaceAndPath(
                    NestScreensMod.MODID, "dynamic/screen_" + TEX_SEQ.getAndIncrement());
            this.glSlot = new GlTextureSlot(texId);
            this.session = new NestMediaSession(pos);
        }

        void updateData(ScreenBlockEntity be) {
            this.data = be.snapshot();
            if (be.getBlockState().hasProperty(MediaScreenBlock.FACING)) {
                this.facing = be.getBlockState().getValue(MediaScreenBlock.FACING);
            }
            if (be.getBlockState().getBlock() instanceof MediaScreenBlock msb) {
                this.projector = msb.isProjector();
            }
        }

        double centerX() { return pos.getX() + 0.5 + (data != null ? orientedOffsetX() : 0.0); }
        double centerY() { return pos.getY() + 0.5 + (data != null ? data.offsetYBlocks() : 0.0); }
        double centerZ() { return pos.getZ() + 0.5 + (data != null ? orientedOffsetZ() : 0.0); }

        private double orientedOffsetX() {
            if (data == null) return 0.0;
            float ox = data.offsetXBlocks(), oz = data.offsetZBlocks();
            return switch (facing) {
                case SOUTH -> -ox;
                case WEST -> -oz;
                case EAST -> oz;
                default -> ox;
            };
        }

        private double orientedOffsetZ() {
            if (data == null) return 0.0;
            float ox = data.offsetXBlocks(), oz = data.offsetZBlocks();
            return switch (facing) {
                case SOUTH -> -oz;
                case WEST -> ox;
                case EAST -> -ox;
                default -> oz;
            };
        }

        double distanceSqToCenter(Vec3 cam) {
            double dx = centerX() - cam.x;
            double dy = centerY() - cam.y;
            double dz = centerZ() - cam.z;
            return dx * dx + dy * dy + dz * dz;
        }

        void tickActive(Vec3 cam) {
            if (data == null || data.url().isEmpty() || !data.playing()) return;
            String sanitized = NestUrlUtil.sanitize(data.url(), NestScreensClient.allowLocalUrls);
            if (sanitized.isEmpty()) return;

            NestMediaSession.Status st = session.status();
            boolean isBusy = st == NestMediaSession.Status.LOADING || st == NestMediaSession.Status.TOOLS;
            boolean isActiveOrPaused = st == NestMediaSession.Status.PLAYING || st == NestMediaSession.Status.PAUSED;
            boolean urlChanged = !sanitized.equals(loadedUrl);
            boolean seqChanged = loadedSeq != data.stateSeq();
            boolean seekJump = isActiveOrPaused && seqChanged
                    && Math.abs(session.positionMs() - data.positionMs()) > 4000L;
            boolean explicitReload = seqChanged && !isBusy && data.positionMs() < 1500L && session.positionMs() > 3000L;

            if (!urlChanged && isActiveOrPaused && seekJump && session.seekTo(data.positionMs())) {
                loadedSeq = data.stateSeq();
            } else {
                boolean needStart = urlChanged
                        || st == NestMediaSession.Status.IDLE
                        || (st == NestMediaSession.Status.ERROR && seqChanged)
                        || explicitReload;

                if (needStart && !(data.paused() && st == NestMediaSession.Status.IDLE && !urlChanged)) {
                    loadedUrl = sanitized;
                    loadedSeq = data.stateSeq();
                    session.start(sanitized, data, data.positionMs());
                } else {
                    loadedSeq = data.stateSeq();
                }
            }

            session.updateRuntimeParams(data, centerX(), centerY(), centerZ(), cam);
        }

        void releaseSessionOnly() {
            loadedUrl = "";
            session.stop();
        }

        void releaseSessionAndTexture() {
            releaseSessionOnly();
            Minecraft.getInstance().execute(glSlot::unregister);
        }
    }
}
"""

# 10. MediaScreenRenderer (MC 26.3 BlockEntityRenderer + Zero-Copy SubmitNodeCollector)
FILES["com/thenest/screens/client/MediaScreenRenderer.java"] = """package com.thenest.screens.client;

import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.math.Axis;
import com.thenest.lib.client.render.NestRender;
import com.thenest.lib.util.NestMath;
import com.thenest.screens.NestScreensMod;
import com.thenest.screens.common.MediaScreenBlock;
import com.thenest.screens.common.ScreenBlockEntity;
import com.thenest.screens.common.ScreenStateData;
import net.minecraft.client.renderer.SubmitNodeCollector;
import net.minecraft.client.renderer.blockentity.BlockEntityRenderer;
import net.minecraft.client.renderer.blockentity.BlockEntityRendererProvider;
import net.minecraft.client.renderer.blockentity.state.BlockEntityRenderState;
import net.minecraft.client.renderer.feature.ModelFeatureRenderer;
import net.minecraft.client.renderer.rendertype.RenderType;
import net.minecraft.client.renderer.rendertype.RenderTypes;
import net.minecraft.client.renderer.state.level.CameraRenderState;
import net.minecraft.core.Direction;
import net.minecraft.resources.Identifier;
import net.minecraft.util.LightCoordsUtil;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

public final class MediaScreenRenderer implements BlockEntityRenderer<ScreenBlockEntity, MediaScreenRenderer.ScreenRenderState> {
    private static final Identifier BLANK_TEX =
            Identifier.fromNamespaceAndPath(NestScreensMod.MODID, "textures/block/screen_blank.png");

    public static final class ScreenRenderState extends BlockEntityRenderState {
        public Direction facing = Direction.NORTH;
        public boolean projector = false;
        public ScreenStateData data;
        public Identifier activeTexId = BLANK_TEX;
        public int mediaWidth = 16;
        public int mediaHeight = 9;
        public boolean hasFrame = false;
        public boolean hovered = false;
    }

    public MediaScreenRenderer(BlockEntityRendererProvider.Context ctx) {}

    @Override
    public ScreenRenderState createRenderState() {
        return new ScreenRenderState();
    }

    @Override
    public void extractRenderState(ScreenBlockEntity be, ScreenRenderState state, float partialTick,
                                   Vec3 camPos, ModelFeatureRenderer.CrumblingOverlay breakProgress) {
        BlockEntityRenderer.super.extractRenderState(be, state, partialTick, camPos, breakProgress);

        if (be.getBlockState().hasProperty(MediaScreenBlock.FACING)) {
            state.facing = be.getBlockState().getValue(MediaScreenBlock.FACING);
        }
        state.projector = (be.getBlockState().getBlock() instanceof MediaScreenBlock msb) && msb.isProjector();
        NestScreensClient.captureRenderThread();
        ClientMediaManager.ManagedScreen ms = ClientMediaManager.getOrCreate(be.getBlockPos(), be);
        state.data = be.snapshot();
        state.activeTexId = BLANK_TEX;
        state.hasFrame = false;
        state.mediaWidth = 16;
        state.mediaHeight = 9;
        state.hovered = ClientMediaManager.isHovered(be.getBlockPos());

        if (state.data.playing()) {
            long wmTex = ms.session.textureId();
            int mw = ms.session.mediaWidth();
            int mh = ms.session.mediaHeight();
            if (wmTex > 0L && mw > 0 && mh > 0) {
                ms.glSlot.bindExternal((int) wmTex, mw, mh);
                state.activeTexId = ms.glSlot.id();
                state.mediaWidth = mw;
                state.mediaHeight = mh;
                state.hasFrame = true;
            }
        }
    }

    @Override
    public void submit(ScreenRenderState state, PoseStack poseStack, SubmitNodeCollector collector, CameraRenderState camera) {
        ScreenStateData d = state.data;
        if (d == null) return;

        float w = d.widthBlocks();
        float h = d.heightBlocks();
        float ox = d.offsetXBlocks();
        float oy = d.offsetYBlocks();
        float oz = d.offsetZBlocks();

        poseStack.pushPose();
        // Rotate around block center according to block horizontal FACING (+Z faces South by default, rotate so local +Z faces outward)
        poseStack.translate(0.5f, 0.5f, 0.5f);
        float yRotDeg = switch (state.facing) {
            case SOUTH -> 0.0f;
            case WEST -> -90.0f;
            case NORTH -> 180.0f;
            case EAST -> 90.0f;
            default -> 0.0f;
        };
        poseStack.rotateDegrees(Axis.YP, yRotDeg);
        poseStack.translate(ox, oy, oz);
        if (d.pitchDeg() != 0) {
            poseStack.rotateDegrees(Axis.XP, (float) d.pitchDeg());
        }

        // Frame plane Z offset (wall frame flush front at z = -0.24 vs projector floating plane at z = 0)
        float baseZ = state.projector ? 0.0f : -0.24f;
        float halfW = w * 0.5f;
        float halfH = h * 0.5f;

        int packedLight = d.emissive() ? LightCoordsUtil.FULL_BRIGHT : state.lightCoords;
        int mediaColor = NestMath.packRgbBrightness(d.brightness(), 255);
        int bgColor = 0xFF0E1016;

        // Sleek slim outer chassis backing when not projector or double-sided
        if (!state.projector) {
            float border = 0.045f;
            RenderType frameType = RenderTypes.entitySolid(BLANK_TEX);
            collector.submitCustomGeometry(poseStack, frameType, (pose, vc) -> {
                // Dark letterbox backdrop front (+Z)
                NestRender.emitQuadXY(pose, vc,
                        -halfW - border, -halfH - border, halfW + border, halfH + border,
                        baseZ - 0.005f, 0f, 0f, 1f, 1f, 0xFF1A1E28, state.lightCoords, -1f);
                // Solid back cover (-Z facing away from viewer)
                NestRender.vertex(pose, vc, halfW + border, halfH + border, baseZ - 0.03f, 0xFF1A1E28, 0f, 0f, state.lightCoords, 0f, 0f, -1f);
                NestRender.vertex(pose, vc, halfW + border, -halfH - border, baseZ - 0.03f, 0xFF1A1E28, 0f, 1f, state.lightCoords, 0f, 0f, -1f);
                NestRender.vertex(pose, vc, -halfW - border, -halfH - border, baseZ - 0.03f, 0xFF1A1E28, 1f, 1f, state.lightCoords, 0f, 0f, -1f);
                NestRender.vertex(pose, vc, -halfW - border, halfH + border, baseZ - 0.03f, 0xFF1A1E28, 1f, 0f, state.lightCoords, 0f, 0f, -1f);
            });
        }

        // Aspect-fitted media quad (or matte standby canvas when blank)
        NestMath.AspectRect rect = state.hasFrame
                ? NestMath.computeAspectFit(d.fitMode(), w, h, state.mediaWidth, state.mediaHeight, d.flipY())
                : new NestMath.AspectRect(0f, 0f, w, h, 0f, 0f, 1f, 1f);

        float qx0 = -halfW + rect.x0();
        float qy0 = -halfH + rect.y0();
        float qx1 = -halfW + rect.x1();
        float qy1 = -halfH + rect.y1();
        float frontZ = baseZ + 0.006f;

        // Letterbox black screen canvas behind aspect-fitted frame
        if (state.hasFrame && (rect.x0() > 0.001f || rect.y0() > 0.001f)) {
            collector.submitCustomGeometry(poseStack, RenderTypes.entitySolid(BLANK_TEX), (pose, vc) -> {
                NestRender.emitQuadXY(pose, vc, -halfW, -halfH, halfW, halfH, baseZ + 0.002f, 0f, 0f, 1f, 1f, bgColor, state.lightCoords, 1f);
            });
        }

        RenderType screenType = (state.hasFrame && d.emissive())
                ? RenderTypes.entityTranslucentEmissive(state.activeTexId)
                : RenderTypes.entitySolid(state.activeTexId);
        int drawColor = state.hasFrame ? mediaColor : bgColor;

        collector.submitCustomGeometry(poseStack, screenType, (pose, vc) -> {
            // Front face (+Z)
            NestRender.emitQuadXY(pose, vc, qx0, qy0, qx1, qy1, frontZ,
                    rect.u0(), rect.v0(), rect.u1(), rect.v1(), drawColor, packedLight, 1f);
            if (d.doubleSided()) {
                float backZ = baseZ - 0.032f;
                NestRender.vertex(pose, vc, qx1, qy1, backZ, drawColor, rect.u0(), rect.v0(), packedLight, 0f, 0f, -1f);
                NestRender.vertex(pose, vc, qx1, qy0, backZ, drawColor, rect.u0(), rect.v1(), packedLight, 0f, 0f, -1f);
                NestRender.vertex(pose, vc, qx0, qy0, backZ, drawColor, rect.u1(), rect.v1(), packedLight, 0f, 0f, -1f);
                NestRender.vertex(pose, vc, qx0, qy1, backZ, drawColor, rect.u1(), rect.v0(), packedLight, 0f, 0f, -1f);
            }
        });

        if (state.hovered) {
            float t = 0.025f;
            float hz = frontZ + 0.004f;
            int hCol = 0xD8FFAA33;
            float bx0 = -halfW - 0.02f, bx1 = halfW + 0.02f;
            float by0 = -halfH - 0.02f, by1 = halfH + 0.02f;
            collector.submitCustomGeometry(poseStack, RenderTypes.entityTranslucentEmissive(BLANK_TEX), (pose, vc) -> {
                NestRender.emitQuadXY(pose, vc, bx0, by1 - t, bx1, by1, hz, 0f, 0f, 1f, 1f, hCol, LightCoordsUtil.FULL_BRIGHT, 1f);
                NestRender.emitQuadXY(pose, vc, bx0, by0, bx1, by0 + t, hz, 0f, 0f, 1f, 1f, hCol, LightCoordsUtil.FULL_BRIGHT, 1f);
                NestRender.emitQuadXY(pose, vc, bx0, by0 + t, bx0 + t, by1 - t, hz, 0f, 0f, 1f, 1f, hCol, LightCoordsUtil.FULL_BRIGHT, 1f);
                NestRender.emitQuadXY(pose, vc, bx1 - t, by0 + t, bx1, by1 - t, hz, 0f, 0f, 1f, 1f, hCol, LightCoordsUtil.FULL_BRIGHT, 1f);
            });
        }

        poseStack.popPose();
    }

    @Override
    public boolean shouldRenderOffScreen() {
        return true;
    }

    @Override
    public int getViewDistance() {
        return 128;
    }

    @Override
    public AABB getRenderBoundingBox(ScreenBlockEntity be) {
        return AABB.ofSize(Vec3.atCenterOf(be.getBlockPos()), 28.0, 20.0, 28.0);
    }
}
"""

# 11. Sleek Dark Config GUI (powered by nest_lib UI Theme & Widgets)
FILES["com/thenest/screens/client/ScreenConfigScreen.java"] = """package com.thenest.screens.client;

import com.thenest.lib.client.NestClientNet;
import com.thenest.lib.client.ui.NestTheme;
import com.thenest.lib.client.ui.NestWidgets;
import com.thenest.lib.util.NestMath;
import com.thenest.lib.util.NestUrlUtil;
import com.thenest.screens.common.ScreenStateData;
import com.thenest.screens.net.ScreenActionPayload;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.input.KeyEvent;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;

public final class ScreenConfigScreen extends Screen {
    private final BlockPos pos;
    private ScreenStateData state;

    private int px, py, pw, ph;
    private EditBox urlBox;
    private NestWidgets.NestIntSlider wSlider, hSlider, volSlider, maxDistSlider;
    private NestWidgets.NestButton playPauseBtn;

    private int width10, height10, ox10, oy10, oz10, pitchDeg;
    private int volume, minDist, maxDist, brightness, fitMode;
    private boolean emissive, doubleSided, loop, muted, flipY, locked;
    private String feedback = "";

    public ScreenConfigScreen(BlockPos pos, ScreenStateData initial) {
        super(Component.literal("Nest Media Screen"));
        this.pos = pos;
        this.state = initial;
        copyFieldsFrom(initial);
    }

    public boolean isForPos(BlockPos other) {
        return pos.equals(other);
    }

    public void refreshFromServer(ScreenStateData updated) {
        this.state = updated;
        copyFieldsFrom(updated);
        if (playPauseBtn != null) {
            boolean isPlaying = updated.playing() && !updated.paused();
            playPauseBtn.setLabelAndStyle(isPlaying ? "Pause" : "Play",
                    isPlaying ? NestWidgets.STYLE_ACCENT : NestWidgets.STYLE_OK);
        }
    }

    private void copyFieldsFrom(ScreenStateData d) {
        this.width10 = d.width10();
        this.height10 = d.height10();
        this.ox10 = d.offsetX10();
        this.oy10 = d.offsetY10();
        this.oz10 = d.offsetZ10();
        this.pitchDeg = d.pitchDeg();
        this.volume = d.volume();
        this.minDist = d.minDist();
        this.maxDist = d.maxDist();
        this.brightness = d.brightness();
        this.fitMode = d.fitMode();
        this.emissive = d.emissive();
        this.doubleSided = d.doubleSided();
        this.loop = d.loop();
        this.muted = d.muted();
        this.flipY = d.flipY();
        this.locked = d.locked();
    }

    @Override
    protected void init() {
        super.init();
        pw = Math.min(372, this.width - 24);
        ph = Math.min(168, this.height - 20);
        px = (this.width - pw) / 2;
        py = (this.height - ph) / 2;

        int innerX = px + 12;
        int innerW = pw - 24;
        int y = py + 36;

        // Row 1: URL bar + Load button
        String prevUrl = urlBox != null ? urlBox.getValue() : state.url();
        urlBox = new EditBox(this.font, innerX + 3, y + 4, innerW - 60, 12, Component.literal("URL"));
        urlBox.setMaxLength(NestUrlUtil.MAX_URL_LENGTH);
        urlBox.setBordered(false);
        urlBox.setHint(Component.literal("Paste YouTube, Twitch, MP4, GIF, PNG URL..."));
        urlBox.setValue(prevUrl);
        this.addRenderableWidget(urlBox);

        this.addRenderableWidget(new NestWidgets.NestButton(
                this.font, innerX + innerW - 52, y, 52, 18, "Load", NestWidgets.STYLE_ACCENT,
                () -> sendApplyAll("load", "Loading...")));
        y += 23;

        // Row 2: Transport controls
        int colW = (innerW - 18) / 4;
        boolean playingNow = state.playing() && !state.paused();
        playPauseBtn = new NestWidgets.NestButton(
                this.font, innerX, y, colW, 18,
                playingNow ? "Pause" : "Play",
                playingNow ? NestWidgets.STYLE_ACCENT : NestWidgets.STYLE_OK,
                () -> sendAction(state.playing() && !state.paused() ? "pause" : "play", 0));
        this.addRenderableWidget(playPauseBtn);

        this.addRenderableWidget(new NestWidgets.NestButton(
                this.font, innerX + (colW + 6), y, colW, 18, "Stop", NestWidgets.STYLE_DANGER,
                () -> sendAction("stop", 0)));

        this.addRenderableWidget(new NestWidgets.NestButton(
                this.font, innerX + (colW + 6) * 2, y, colW, 18, "-10s", NestWidgets.STYLE_NEUTRAL,
                () -> sendAction("seek", Math.max(0, (int) (getLiveClientPosMs() / 1000L) - 10))));

        this.addRenderableWidget(new NestWidgets.NestButton(
                this.font, innerX + (colW + 6) * 3, y, colW, 18, "+10s", NestWidgets.STYLE_NEUTRAL,
                () -> sendAction("seek", (int) (getLiveClientPosMs() / 1000L) + 10)));
        y += 23;

        // Row 3: Screen Size (Width, Height, 16:9 snap)
        int snapW = 38;
        int sizeSliderW = (innerW - snapW - 10) / 2;
        wSlider = new NestWidgets.NestIntSlider(this.font, innerX, y, sizeSliderW, 16,
                "W: ", "x0.1b", 5, 160, width10, v -> width10 = v);
        hSlider = new NestWidgets.NestIntSlider(this.font, innerX + sizeSliderW + 5, y, sizeSliderW, 16,
                "H: ", "x0.1b", 5, 90, height10, v -> height10 = v);
        this.addRenderableWidget(wSlider);
        this.addRenderableWidget(hSlider);
        this.addRenderableWidget(new NestWidgets.NestButton(
                this.font, innerX + innerW - snapW, y, snapW, 16, "16:9", NestWidgets.STYLE_NEUTRAL, () -> {
            int curH = Math.max(10, Math.round(width10 * 9.0f / 16.0f));
            height10 = NestMath.clamp(curH, 5, 90);
            if (hSlider != null) hSlider.setValueSilent(height10);
            feedback = "Snapped to 16:9 aspect.";
        }));
        y += 20;

        // Row 4: Audio (Volume + Range)
        int halfW = (innerW - 6) / 2;
        volSlider = new NestWidgets.NestIntSlider(this.font, innerX, y, halfW, 16,
                "Vol: ", "%", 0, 100, volume, v -> volume = v);
        maxDistSlider = new NestWidgets.NestIntSlider(this.font, innerX + halfW + 6, y, halfW, 16,
                "Range: ", "m", 8, 96, maxDist, v -> maxDist = v);
        this.addRenderableWidget(volSlider);
        this.addRenderableWidget(maxDistSlider);
        y += 22;

        // Row 5: Quick toggles + Save + Close
        int togW = 62;
        this.addRenderableWidget(new NestWidgets.NestToggle(this.font, innerX, y, togW, 16, "Loop", () -> loop, v -> loop = v));
        this.addRenderableWidget(new NestWidgets.NestToggle(this.font, innerX + togW + 4, y, togW, 16, "Mute", () -> muted, v -> muted = v));
        this.addRenderableWidget(new NestWidgets.NestToggle(this.font, innerX + (togW + 4) * 2, y, togW, 16, "Lock", () -> locked, v -> locked = v));

        this.addRenderableWidget(new NestWidgets.NestButton(
                this.font, px + pw - 114, y, 54, 16, "Save", NestWidgets.STYLE_OK,
                () -> sendApplyAll("apply_all", "Saved.")));
        this.addRenderableWidget(new NestWidgets.NestButton(
                this.font, px + pw - 56, y, 44, 16, "Close", NestWidgets.STYLE_NEUTRAL, this::onClose));
    }

    private long getLiveClientPosMs() {
        var ms = ClientMediaManager.getExisting(pos);
        if (ms != null && ms.session.positionMs() > 0L) {
            return ms.session.positionMs();
        }
        return state.positionMs();
    }

    private void sendAction(String action, int intArg) {
        NestClientNet.sendToServer(new ScreenActionPayload(pos, action, intArg, buildSnapshotFromUi()));
        feedback = "Sent: " + action;
    }

    private void sendApplyAll(String action, String msg) {
        String raw = urlBox != null ? urlBox.getValue() : state.url();
        String sanitized = raw == null || raw.isBlank() ? "" : NestUrlUtil.sanitize(raw, NestScreensClient.allowLocalUrls);
        if (!raw.isBlank() && sanitized.isEmpty()) {
            feedback = "§cInvalid or unsupported URL (use http:// or https://).";
            return;
        }
        if (urlBox != null) urlBox.setValue(sanitized);
        ScreenStateData out = new ScreenStateData(
                sanitized, width10, height10, ox10, oy10, oz10, pitchDeg,
                volume, minDist, maxDist, brightness, fitMode,
                emissive, doubleSided, loop, muted, state.playing(), state.paused(), flipY, locked,
                state.ownerUuid(), state.ownerName(), state.positionMs(), state.durationMs(), state.stateSeq()
        );
        NestClientNet.sendToServer(new ScreenActionPayload(pos, action, 0, out));
        feedback = msg;
    }

    private ScreenStateData buildSnapshotFromUi() {
        return new ScreenStateData(
                state.url(), width10, height10, ox10, oy10, oz10, pitchDeg,
                volume, minDist, maxDist, brightness, fitMode,
                emissive, doubleSided, loop, muted, state.playing(), state.paused(), flipY, locked,
                state.ownerUuid(), state.ownerName(), state.positionMs(), state.durationMs(), state.stateSeq()
        );
    }

    @Override
    public void extractBackground(GuiGraphicsExtractor g, int mouseX, int mouseY, float partialTick) {
        this.extractTransparentBackground(g);
    }

    @Override
    public void extractRenderState(GuiGraphicsExtractor g, int mouseX, int mouseY, float partialTick) {
        NestTheme.drawPanel(g, px, py, pw, ph);
        NestTheme.drawHeader(g, this.font, px, py, pw, 30,
                "NEST MEDIA SCREEN",
                "Pos " + pos.getX() + ", " + pos.getY() + ", " + pos.getZ());

        // URL Box Frame
        int urlX = px + 12;
        int urlY = py + 36;
        int urlW = pw - 24 - 56;
        NestTheme.drawInputBoxFrame(g, urlX, urlY, urlW, 18, urlBox != null && urlBox.isFocused());

        // Live player telemetry pill in top-right header
        String statusStr = "IDLE";
        int badgeCol = NestTheme.SURFACE_ALT;
        var ms = ClientMediaManager.getExisting(pos);
        if (ms != null) {
            NestMediaSession s = ms.session;
            statusStr = s.status().name();
            if (s.status() == NestMediaSession.Status.PLAYING && s.durationMs() > 0L) {
                statusStr = NestMath.formatDurationMs(s.positionMs()) + " / " + NestMath.formatDurationMs(s.durationMs());
                badgeCol = NestTheme.GREEN;
            } else if (s.status() == NestMediaSession.Status.PLAYING) {
                String det = s.statusDetail();
                statusStr = det.isEmpty() ? "PLAYING" : det;
                badgeCol = NestTheme.GREEN;
            } else if (s.status() == NestMediaSession.Status.LOADING || s.status() == NestMediaSession.Status.TOOLS) {
                statusStr = s.statusDetail().isEmpty() ? s.status().name() : s.statusDetail();
                badgeCol = NestTheme.ACCENT_BTN;
            } else if (s.status() == NestMediaSession.Status.ERROR) {
                statusStr = s.statusDetail().isEmpty() ? "ERROR" : s.statusDetail();
                badgeCol = NestTheme.RED;
            }
        }
        NestTheme.drawPill(g, this.font, px + pw - 118, py + 7, 106, 16, statusStr, badgeCol, NestTheme.TEXT);

        super.extractRenderState(g, mouseX, mouseY, partialTick);

        if (!feedback.isEmpty()) {
            g.text(this.font, feedback, px + 12, py + ph - 15, NestTheme.ACCENT, false);
        }
    }

    @Override
    public boolean keyPressed(KeyEvent event) {
        if (this.urlBox != null && this.urlBox.isFocused()) {
            if (event.key() == 256) {
                this.urlBox.setFocused(false);
                return true;
            }
            if (event.key() == 257 || event.key() == 335) {
                sendApplyAll("load", "Loading...");
                return true;
            }
            return this.urlBox.keyPressed(event);
        }
        return super.keyPressed(event);
    }

    @Override
    public boolean isPauseScreen() {
        return false;
    }
}
"""


def write_resources():
    ns = NestScreens = "nest_screens"

    def put_json(rel, obj):
        p = os.path.join(RES_DIR, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            json.dump(obj, f, indent=2)

    def put_bytes(rel, data):
        p = os.path.join(RES_DIR, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)

    # Textures
    put_bytes(f"assets/{ns}/textures/block/media_frame.png", _png_frame_chassis())
    put_bytes(f"assets/{ns}/textures/block/media_projector.png", _png_projector())
    put_bytes(f"assets/{ns}/textures/block/screen_blank.png", _png_screen_blank())
    put_bytes(f"assets/{ns}/textures/item/media_remote.png", _png_remote())

    # Blockstates
    for b in ("media_frame", "media_projector"):
        put_json(f"assets/{ns}/blockstates/{b}.json", {
            "variants": {
                "facing=north": {"model": f"{ns}:block/{b}"},
                "facing=east":  {"model": f"{ns}:block/{b}", "y": 90},
                "facing=south": {"model": f"{ns}:block/{b}", "y": 180},
                "facing=west":  {"model": f"{ns}:block/{b}", "y": 270},
            }
        })

    # Block models (detailed multi-part 3D Blockbench-style shapes)
    put_json(f"assets/{ns}/models/block/media_frame.json", {
        "parent": "minecraft:block/block",
        "textures": {
            "frame": f"{ns}:block/media_frame",
            "screen": f"{ns}:block/screen_blank",
            "particle": f"{ns}:block/media_frame",
        },
        "elements": [
            {
                "name": "wall_mount_bracket",
                "from": [4, 4, 14],
                "to": [12, 12, 16],
                "faces": {
                    "north": {"uv": [0, 0, 16, 16], "texture": "#frame"},
                    "south": {"uv": [0, 0, 16, 16], "texture": "#frame"},
                    "west":  {"uv": [14, 0, 16, 16], "texture": "#frame"},
                    "east":  {"uv": [0, 0, 2, 16], "texture": "#frame"},
                    "up":    {"uv": [0, 14, 16, 16], "texture": "#frame"},
                    "down":  {"uv": [0, 0, 16, 2], "texture": "#frame"},
                }
            },
            {
                "name": "bezel_panel",
                "from": [0.5, 1.5, 12],
                "to": [15.5, 14.5, 14],
                "faces": {
                    "north": {"uv": [0, 0, 16, 16], "texture": "#frame"},
                    "south": {"uv": [0, 0, 16, 16], "texture": "#frame"},
                    "west":  {"uv": [12, 0, 14, 16], "texture": "#frame"},
                    "east":  {"uv": [2, 0, 4, 16], "texture": "#frame"},
                    "up":    {"uv": [0, 12, 16, 14], "texture": "#frame"},
                    "down":  {"uv": [0, 2, 16, 4], "texture": "#frame"},
                }
            },
            {
                "name": "glass_face",
                "from": [1.5, 2.5, 11.75],
                "to": [14.5, 13.5, 12],
                "faces": {
                    "north": {"uv": [0, 0, 16, 16], "texture": "#screen"},
                }
            }
        ]
    })

    put_json(f"assets/{ns}/models/block/media_projector.json", {
        "parent": "minecraft:block/block",
        "textures": {
            "body": f"{ns}:block/media_projector",
            "particle": f"{ns}:block/media_projector",
        },
        "elements": [
            {
                "name": "chassis",
                "from": [3, 1, 3.5],
                "to": [13, 6, 13.5],
                "faces": {
                    "north": {"uv": [0, 0, 16, 6], "texture": "#body"},
                    "south": {"uv": [0, 0, 16, 6], "texture": "#body"},
                    "west":  {"uv": [0, 0, 16, 6], "texture": "#body"},
                    "east":  {"uv": [0, 0, 16, 6], "texture": "#body"},
                    "up":    {"uv": [0, 0, 16, 6], "texture": "#body"},
                    "down":  {"uv": [0, 0, 16, 6], "texture": "#body"},
                }
            },
            {
                "name": "lens_barrel",
                "from": [5.5, 2, 1.5],
                "to": [10.5, 5.5, 3.5],
                "faces": {
                    "north": {"uv": [5, 6, 11, 12], "texture": "#body"},
                    "south": {"uv": [0, 0, 6, 6], "texture": "#body"},
                    "west":  {"uv": [0, 0, 4, 4], "texture": "#body"},
                    "east":  {"uv": [0, 0, 4, 4], "texture": "#body"},
                    "up":    {"uv": [0, 0, 4, 4], "texture": "#body"},
                    "down":  {"uv": [0, 0, 4, 4], "texture": "#body"},
                }
            },
            {
                "name": "foot_fl",
                "from": [3.5, 0, 4],
                "to": [5, 1, 5.5],
                "faces": {
                    "north": {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "south": {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "west":  {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "east":  {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "down":  {"uv": [14, 14, 16, 16], "texture": "#body"},
                }
            },
            {
                "name": "foot_fr",
                "from": [11, 0, 4],
                "to": [12.5, 1, 5.5],
                "faces": {
                    "north": {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "south": {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "west":  {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "east":  {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "down":  {"uv": [14, 14, 16, 16], "texture": "#body"},
                }
            },
            {
                "name": "foot_bl",
                "from": [3.5, 0, 11.5],
                "to": [5, 1, 13],
                "faces": {
                    "north": {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "south": {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "west":  {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "east":  {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "down":  {"uv": [14, 14, 16, 16], "texture": "#body"},
                }
            },
            {
                "name": "foot_br",
                "from": [11, 0, 11.5],
                "to": [12.5, 1, 13],
                "faces": {
                    "north": {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "south": {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "west":  {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "east":  {"uv": [14, 14, 16, 16], "texture": "#body"},
                    "down":  {"uv": [14, 14, 16, 16], "texture": "#body"},
                }
            }
        ]
    })

    # Item models + MC 1.21.4+ / 26.3 Client Items definitions
    for b in ("media_frame", "media_projector"):
        put_json(f"assets/{ns}/models/item/{b}.json", {"parent": f"{ns}:block/{b}"})
        put_json(f"assets/{ns}/items/{b}.json", {
            "model": {"type": "minecraft:model", "model": f"{ns}:item/{b}"}
        })

    put_json(f"assets/{ns}/models/item/media_remote.json", {
        "parent": "minecraft:item/generated",
        "textures": {"layer0": f"{ns}:item/media_remote"},
    })
    put_json(f"assets/{ns}/items/media_remote.json", {
        "model": {"type": "minecraft:model", "model": f"{ns}:item/media_remote"}
    })

    # Lang
    put_json(f"assets/{ns}/lang/en_us.json", {
        f"block.{ns}.media_frame": "Media Screen Frame",
        f"block.{ns}.media_projector": "Cinema Media Projector",
        f"item.{ns}.media_remote": "Media Screen Remote",
    })

    # Loot tables
    for b in ("media_frame", "media_projector"):
        put_json(f"data/{ns}/loot_table/blocks/{b}.json", {
            "type": "minecraft:block",
            "pools": [{
                "rolls": 1.0,
                "bonus_rolls": 0.0,
                "entries": [{"type": "minecraft:item", "name": f"{ns}:{b}"}],
                "conditions": [{"condition": "minecraft:survives_explosion"}],
            }]
        })

    # Pickaxe mineable tag
    put_json("data/minecraft/tags/block/mineable/pickaxe.json", {
        "replace": False,
        "values": [f"{ns}:media_frame", f"{ns}:media_projector"],
    })

    # Survival crafting recipes
    put_json(f"data/{ns}/recipe/media_frame.json", {
        "type": "minecraft:crafting_shaped",
        "category": "redstone",
        "pattern": ["IGI", "GRG", "III"],
        "key": {
            "I": "minecraft:iron_ingot",
            "G": "minecraft:glass_pane",
            "R": "minecraft:redstone",
        },
        "result": {"id": f"{ns}:media_frame", "count": 1},
    })
    put_json(f"data/{ns}/recipe/media_projector.json", {
        "type": "minecraft:crafting_shaped",
        "category": "redstone",
        "pattern": [" I ", "GAL", "IRI"],
        "key": {
            "I": "minecraft:iron_ingot",
            "G": "minecraft:glass",
            "A": "minecraft:amethyst_shard",
            "L": "minecraft:redstone_lamp",
            "R": "minecraft:redstone",
        },
        "result": {"id": f"{ns}:media_projector", "count": 1},
    })
    put_json(f"data/{ns}/recipe/media_remote.json", {
        "type": "minecraft:crafting_shaped",
        "category": "redstone",
        "pattern": [" E ", "IRI", " B "],
        "key": {
            "E": "minecraft:redstone_torch",
            "I": "minecraft:iron_ingot",
            "R": "minecraft:redstone",
            "B": "minecraft:stone_button",
        },
        "result": {"id": f"{ns}:media_remote", "count": 1},
    })


def build():
    if os.path.exists(WORK):
        shutil.rmtree(WORK)
    os.makedirs(SRC_DIR, exist_ok=True)
    os.makedirs(CLS_DIR, exist_ok=True)
    os.makedirs(RES_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(OUT_JAR), exist_ok=True)

    if not os.path.isfile(NEST_LIB_JAR):
        raise FileNotFoundError(f"Build nest_lib first: {NEST_LIB_JAR}")
    if not os.path.isfile(WATERMEDIA_JAR):
        raise FileNotFoundError(f"Missing WaterMedia JAR: {WATERMEDIA_JAR}")

    java_files = []
    for rel, content in FILES.items():
        p = os.path.join(SRC_DIR, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        java_files.append(p)

    write_resources()

    gson_jars = sorted(glob.glob(os.path.join(LIB_ROOT, "com/google/code/gson/gson/**/*.jar"), recursive=True))
    cp_jars = [MC_PATCHED, NF_UNIV, NEST_LIB_JAR, WATERMEDIA_JAR] + ([gson_jars[-1]] if gson_jars else [])
    for pattern in [
        "net/neoforged/**/*.jar",
        "com/mojang/**/*.jar",
        "io/netty/**/*.jar",
        "org/joml/**/*.jar",
        "org/lwjgl/**/*.jar",
        "com/google/guava/**/*.jar",
        "org/slf4j/**/*.jar",
        "it/unimi/dsi/**/*.jar",
    ]:
        cp_jars.extend(glob.glob(os.path.join(LIB_ROOT, pattern), recursive=True))

    cp_str = ";".join(dict.fromkeys(cp_jars)).replace("\\", "/")
    cp_file = os.path.join(WORK, "cp.txt")
    with open(cp_file, "w", encoding="utf-8") as f:
        f.write(f'-cp "{cp_str}"\n')
        for jp in java_files:
            f.write(f'"{jp.replace(chr(92), "/")}"\n')

    cmd = [JAVAC, "-encoding", "UTF-8", "--release", "25", "-d", CLS_DIR, f"@{cp_file}"]
    print(f"Compiling {len(java_files)} source files for nest_screens...")
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print("STDOUT:", res.stdout)
        print("STDERR:", res.stderr)
        raise SystemExit(res.returncode)

    with zipfile.ZipFile(OUT_JAR, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("META-INF/neoforge.mods.toml", MODS_TOML)
        for base in (CLS_DIR, RES_DIR):
            for root, _dirs, files in os.walk(base):
                for fn in files:
                    full = os.path.join(root, fn)
                    arc = os.path.relpath(full, base).replace("\\", "/")
                    zf.write(full, arc)

    shutil.rmtree(WORK, ignore_errors=True)
    print(f"Built {OUT_JAR} ({os.path.getsize(OUT_JAR):,} bytes)")


if __name__ == "__main__":
    build()
