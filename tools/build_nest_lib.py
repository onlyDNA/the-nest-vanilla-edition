"""Build nest_lib-1.0.0-neoforge-26.3.jar — Shared foundation library for The Nest custom mods."""

import glob
import json
import os
import shutil
import subprocess
import zipfile

ROOT = r"c:\Users\katen\Desktop\Minecraft Modpack"
WORK = os.path.join(ROOT, "scratch", "nest_lib_build")
SRC_DIR = os.path.join(WORK, "src")
CLS_DIR = os.path.join(WORK, "classes")
OUT_JAR = os.path.join(ROOT, "overrides", "mods", "nest_lib-1.0.0-neoforge-26.3.jar")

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
modId = "nest_lib"
version = "1.0.0"
displayName = "The Nest Core Library (nest_lib)"
authors = "The Nest"
description = '''Shared high-performance core library for The Nest custom mods: bounded async pools, LRU+TTL cache, URL sanitizer, NeoForge network helpers, dark-theme 26.3 UI widgets, and zero-copy OpenGL RenderPearl bridges.'''

[[dependencies.nest_lib]]
modId = "neoforge"
type = "required"
versionRange = "[26.3.0.48-beta,)"
ordering = "NONE"
side = "BOTH"

[[dependencies.nest_lib]]
modId = "minecraft"
type = "required"
versionRange = "[26.3,26.4)"
ordering = "NONE"
side = "BOTH"
"""

FILES: dict[str, str] = {}

# 1. Entry point & Logging
FILES["com/thenest/lib/NestLibMod.java"] = """package com.thenest.lib;

import com.mojang.logging.LogUtils;
import com.thenest.lib.registry.NestCreativeTab;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.common.Mod;
import org.slf4j.Logger;

@Mod(NestLibMod.MODID)
public final class NestLibMod {
    public static final String MODID = "nest_lib";
    public static final String VERSION = "1.0.0";
    public static final Logger LOGGER = LogUtils.getLogger();

    public NestLibMod(IEventBus modBus) {
        NestCreativeTab.registerBus(modBus);
        LOGGER.info("[NestLib] Initialized The Nest Core Library v{}", VERSION);
    }
}
"""

FILES["com/thenest/lib/registry/NestCreativeTab.java"] = """package com.thenest.lib.registry;

import com.thenest.lib.NestLibMod;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.item.CreativeModeTab;
import net.minecraft.world.item.CreativeModeTabs;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.ItemLike;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredRegister;

import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.function.Supplier;

public final class NestCreativeTab {
    public static final DeferredRegister<CreativeModeTab> TABS =
            DeferredRegister.create(Registries.CREATIVE_MODE_TAB, NestLibMod.MODID);

    private static final List<Supplier<? extends ItemLike>> ENTRIES = new CopyOnWriteArrayList<>();
    private static volatile Supplier<ItemStack> iconSupplier;

    public static final DeferredHolder<CreativeModeTab, CreativeModeTab> THE_NEST = TABS.register("the_nest", () ->
            CreativeModeTab.builder()
                    .title(Component.literal("The Nest"))
                    .withTabsBefore(CreativeModeTabs.SPAWN_EGGS)
                    .icon(() -> {
                        if (iconSupplier != null) {
                            ItemStack s = iconSupplier.get();
                            if (s != null && !s.isEmpty()) return s;
                        }
                        if (!ENTRIES.isEmpty()) {
                            ItemLike first = ENTRIES.get(0).get();
                            if (first != null) return new ItemStack(first);
                        }
                        return new ItemStack(Items.PAINTING);
                    })
                    .displayItems((params, output) -> {
                        for (Supplier<? extends ItemLike> sup : ENTRIES) {
                            ItemLike item = sup.get();
                            if (item != null) {
                                output.accept(item);
                            }
                        }
                    })
                    .build()
    );

    public static ResourceKey<CreativeModeTab> key() {
        return THE_NEST.getKey();
    }

    public static void registerBus(IEventBus modBus) {
        TABS.register(modBus);
    }

    public static void setIcon(Supplier<ItemStack> supplier) {
        iconSupplier = supplier;
    }

    public static void addItem(Supplier<? extends ItemLike> item) {
        if (item != null) {
            ENTRIES.add(item);
        }
    }

    private NestCreativeTab() {}
}
"""

# 2. Bounded Async Executor & Debouncer
FILES["com/thenest/lib/util/NestAsync.java"] = """package com.thenest.lib.util;

import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Supplier;

public final class NestAsync {
    private static final ExecutorService IO_POOL = Executors.newFixedThreadPool(4, daemonFactory("Nest-IO-"));
    private static final ExecutorService COMPUTE_POOL = Executors.newFixedThreadPool(
            Math.max(2, Math.min(4, Runtime.getRuntime().availableProcessors() / 2)),
            daemonFactory("Nest-Compute-"));
    private static final ScheduledExecutorService SCHEDULER =
            Executors.newSingleThreadScheduledExecutor(daemonFactory("Nest-Timer-"));
    private static final Map<String, ScheduledFuture<?>> DEBOUNCED = new ConcurrentHashMap<>();

    private NestAsync() {}

    private static ThreadFactory daemonFactory(String prefix) {
        AtomicInteger seq = new AtomicInteger(1);
        return r -> {
            Thread t = new Thread(r, prefix + seq.getAndIncrement());
            t.setDaemon(true);
            return t;
        };
    }

    public static ExecutorService ioPool() {
        return IO_POOL;
    }

    public static ExecutorService computePool() {
        return COMPUTE_POOL;
    }

    public static CompletableFuture<Void> runIo(Runnable task) {
        return CompletableFuture.runAsync(task, IO_POOL);
    }

    public static <T> CompletableFuture<T> supplyIo(Supplier<T> supplier) {
        return CompletableFuture.supplyAsync(supplier, IO_POOL);
    }

    public static CompletableFuture<Void> runCompute(Runnable task) {
        return CompletableFuture.runAsync(task, COMPUTE_POOL);
    }

    public static ScheduledFuture<?> schedule(long delayMs, Runnable task) {
        return SCHEDULER.schedule(task, Math.max(0L, delayMs), TimeUnit.MILLISECONDS);
    }

    public static void debounce(String key, long delayMs, Runnable task) {
        DEBOUNCED.compute(key, (k, prev) -> {
            if (prev != null) {
                prev.cancel(false);
            }
            return SCHEDULER.schedule(() -> {
                DEBOUNCED.remove(k);
                task.run();
            }, Math.max(0L, delayMs), TimeUnit.MILLISECONDS);
        });
    }
}
"""

# 3. Bounded LRU + TTL Cache
FILES["com/thenest/lib/util/NestCache.java"] = """package com.thenest.lib.util;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.function.Function;

public final class NestCache<K, V> {
    private record CacheEntry<V>(V value, long expiresAtMs) {}

    private final int maxSize;
    private final long ttlMs;
    private final Map<K, CacheEntry<V>> map;

    public NestCache(int maxSize, long ttlMs) {
        this.maxSize = Math.max(4, maxSize);
        this.ttlMs = Math.max(0L, ttlMs);
        this.map = new LinkedHashMap<>(16, 0.75f, true) {
            @Override
            protected boolean removeEldestEntry(Map.Entry<K, CacheEntry<V>> eldest) {
                return size() > NestCache.this.maxSize;
            }
        };
    }

    public synchronized V get(K key) {
        CacheEntry<V> e = map.get(key);
        if (e == null) return null;
        if (ttlMs > 0L && System.currentTimeMillis() > e.expiresAtMs()) {
            map.remove(key);
            return null;
        }
        return e.value();
    }

    public synchronized void put(K key, V value) {
        long exp = ttlMs > 0L ? (System.currentTimeMillis() + ttlMs) : Long.MAX_VALUE;
        map.put(key, new CacheEntry<>(value, exp));
    }

    public synchronized void remove(K key) {
        map.remove(key);
    }

    public V getOrCompute(K key, Function<K, V> loader) {
        V cached = get(key);
        if (cached != null) return cached;
        V loaded = loader.apply(key);
        if (loaded != null) put(key, loaded);
        return loaded;
    }

    public synchronized void invalidate(K key) {
        map.remove(key);
    }

    public synchronized void clear() {
        map.clear();
    }

    public synchronized int size() {
        return map.size();
    }
}
"""

# 4. Lightweight Config Helper
FILES["com/thenest/lib/util/NestConfig.java"] = """package com.thenest.lib.util;

import com.thenest.lib.NestLibMod;
import net.neoforged.fml.loading.FMLPaths;

import java.io.IOException;
import java.io.Reader;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Properties;

public final class NestConfig {
    private final Path filePath;
    private final Properties props = new Properties();
    private final Map<String, String> defaults = new LinkedHashMap<>();

    public NestConfig(String fileName) {
        this.filePath = FMLPaths.CONFIGDIR.get().resolve(fileName);
    }

    public NestConfig def(String key, String value) {
        defaults.put(key, value);
        if (!props.containsKey(key)) {
            props.setProperty(key, value);
        }
        return this;
    }

    public NestConfig def(String key, int value) {
        return def(key, Integer.toString(value));
    }

    public NestConfig def(String key, boolean value) {
        return def(key, Boolean.toString(value));
    }

    public NestConfig def(String key, double value) {
        return def(key, Double.toString(value));
    }

    public synchronized void loadOrCreate(String headerComment) {
        for (Map.Entry<String, String> e : defaults.entrySet()) {
            props.setProperty(e.getKey(), e.getValue());
        }
        if (Files.isRegularFile(filePath)) {
            try (Reader r = Files.newBufferedReader(filePath, StandardCharsets.UTF_8)) {
                props.load(r);
            } catch (IOException e) {
                NestLibMod.LOGGER.warn("[NestConfig] Failed reading {}: {}", filePath, e.getMessage());
            }
        }
        save(headerComment);
    }

    public synchronized void save(String headerComment) {
        try {
            Files.createDirectories(filePath.getParent());
            try (Writer w = Files.newBufferedWriter(filePath, StandardCharsets.UTF_8)) {
                props.store(w, headerComment);
            }
        } catch (IOException e) {
            NestLibMod.LOGGER.warn("[NestConfig] Failed saving {}: {}", filePath, e.getMessage());
        }
    }

    public String getString(String key, String fallback) {
        return props.getProperty(key, defaults.getOrDefault(key, fallback)).trim();
    }

    public int getInt(String key, int fallback, int min, int max) {
        try {
            int val = Integer.parseInt(getString(key, Integer.toString(fallback)));
            return NestMath.clamp(val, min, max);
        } catch (NumberFormatException ignored) {
            return fallback;
        }
    }

    public boolean getBool(String key, boolean fallback) {
        String s = getString(key, Boolean.toString(fallback));
        if ("true".equalsIgnoreCase(s) || "1".equals(s) || "yes".equalsIgnoreCase(s)) return true;
        if ("false".equalsIgnoreCase(s) || "0".equals(s) || "no".equalsIgnoreCase(s)) return false;
        return fallback;
    }

    public double getDouble(String key, double fallback, double min, double max) {
        try {
            double val = Double.parseDouble(getString(key, Double.toString(fallback)));
            return NestMath.clampD(val, min, max);
        } catch (NumberFormatException ignored) {
            return fallback;
        }
    }
}
"""

# 5. Fast Math, Aspect Fit & Color Utils
FILES["com/thenest/lib/util/NestMath.java"] = """package com.thenest.lib.util;

import net.minecraft.core.BlockPos;
import net.minecraft.world.phys.Vec3;

public final class NestMath {
    public static final int FIT_CONTAIN = 0;
    public static final int FIT_COVER = 1;
    public static final int FIT_STRETCH = 2;

    public record AspectRect(float x0, float y0, float x1, float y1, float u0, float v0, float u1, float v1) {}

    private NestMath() {}

    public static int clamp(int v, int min, int max) {
        return v < min ? min : (v > max ? max : v);
    }

    public static float clampF(float v, float min, float max) {
        return v < min ? min : (v > max ? max : v);
    }

    public static double clampD(double v, double min, double max) {
        return v < min ? min : (v > max ? max : v);
    }

    public static float lerp(float a, float b, float t) {
        return a + (b - a) * t;
    }

    public static double distSqCenter(BlockPos pos, double px, double py, double pz) {
        double dx = (pos.getX() + 0.5) - px;
        double dy = (pos.getY() + 0.5) - py;
        double dz = (pos.getZ() + 0.5) - pz;
        return dx * dx + dy * dy + dz * dz;
    }

    public static double distSqCenter(BlockPos pos, Vec3 v) {
        return distSqCenter(pos, v.x, v.y, v.z);
    }

    public static AspectRect computeAspectFit(int fitMode, float frameW, float frameH, int mediaW, int mediaH, boolean flipY) {
        float vTop = flipY ? 1.0f : 0.0f;
        float vBot = flipY ? 0.0f : 1.0f;
        if (mediaW <= 0 || mediaH <= 0 || frameW <= 0f || frameH <= 0f || fitMode == FIT_STRETCH) {
            return new AspectRect(0f, 0f, frameW, frameH, 0f, vTop, 1f, vBot);
        }
        float frameAspect = frameW / frameH;
        float mediaAspect = (float) mediaW / (float) mediaH;
        if (fitMode == FIT_CONTAIN) {
            if (Math.abs(frameAspect - mediaAspect) < 0.002f) {
                return new AspectRect(0f, 0f, frameW, frameH, 0f, vTop, 1f, vBot);
            }
            if (mediaAspect > frameAspect) {
                float drawH = frameW / mediaAspect;
                float padY = (frameH - drawH) * 0.5f;
                return new AspectRect(0f, padY, frameW, padY + drawH, 0f, vTop, 1f, vBot);
            } else {
                float drawW = frameH * mediaAspect;
                float padX = (frameW - drawW) * 0.5f;
                return new AspectRect(padX, 0f, padX + drawW, frameH, 0f, vTop, 1f, vBot);
            }
        } else {
            // FIT_COVER
            float u0 = 0f, u1 = 1f, vv0 = vTop, vv1 = vBot;
            if (mediaAspect > frameAspect) {
                float keepRatio = frameAspect / mediaAspect;
                float margin = (1.0f - keepRatio) * 0.5f;
                u0 = margin;
                u1 = 1.0f - margin;
            } else if (mediaAspect < frameAspect) {
                float keepRatio = mediaAspect / frameAspect;
                float margin = (1.0f - keepRatio) * 0.5f;
                vv0 = lerp(vTop, vBot, margin);
                vv1 = lerp(vBot, vTop, margin);
            }
            return new AspectRect(0f, 0f, frameW, frameH, u0, vv0, u1, vv1);
        }
    }

    public static int packRgbBrightness(int brightnessPct, int alpha) {
        int c = clamp((brightnessPct * 255) / 100, 20, 255);
        int a = clamp(alpha, 0, 255);
        return (a << 24) | (c << 16) | (c << 8) | c;
    }

    public static String formatDurationMs(long ms) {
        if (ms <= 0L) return "0:00";
        long totalSec = ms / 1000L;
        long h = totalSec / 3600L;
        long m = (totalSec % 3600L) / 60L;
        long s = totalSec % 60L;
        if (h > 0L) return String.format("%d:%02d:%02d", h, m, s);
        return String.format("%d:%02d", m, s);
    }
}
"""

# 6. Safe URL Validation & Sanitization
FILES["com/thenest/lib/util/NestUrlUtil.java"] = """package com.thenest.lib.util;

import java.net.InetAddress;
import java.net.URI;
import java.util.Locale;

public final class NestUrlUtil {
    public static final int MAX_URL_LENGTH = 1024;

    private NestUrlUtil() {}

    public static String sanitize(String raw, boolean allowLocalNetwork) {
        if (raw == null) return "";
        String s = raw.trim();
        if (s.isEmpty() || s.length() > MAX_URL_LENGTH) return "";

        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c <= 0x1F || c == 0x7F) return "";
        }

        String lower = s.toLowerCase(Locale.ROOT);
        if (!lower.startsWith("http://") && !lower.startsWith("https://")) {
            if (lower.startsWith("127.0.0.1:") || lower.startsWith("127.0.0.1/") || "127.0.0.1".equals(lower)
                    || lower.startsWith("localhost:") || lower.startsWith("localhost/") || "localhost".equals(lower)
                    || lower.startsWith("[::1]:") || lower.startsWith("[::1]/") || "[::1]".equals(lower)) {
                s = "http://" + s;
            } else if (lower.startsWith("youtube.com/") || lower.startsWith("www.youtube.com/")
                    || lower.startsWith("youtu.be/") || lower.startsWith("m.youtube.com/")
                    || lower.startsWith("twitch.tv/") || lower.startsWith("www.twitch.tv/")
                    || lower.startsWith("i.imgur.com/") || lower.startsWith("cdn.")
                    || lower.startsWith("kick.com/")) {
                s = "https://" + s;
            } else {
                return "";
            }
        }

        URI uri;
        try {
            uri = URI.create(s.replace(" ", "%20"));
        } catch (IllegalArgumentException ignored) {
            return "";
        }

        String scheme = uri.getScheme();
        if (scheme == null || (!"http".equalsIgnoreCase(scheme) && !"https".equalsIgnoreCase(scheme))) {
            return "";
        }

        String host = uri.getHost();
        if (host == null || host.isBlank()) return "";
        if (isMetadataOrUnspecifiedHost(host)) {
            return "";
        }
        // Loopback streaming servers (e.g. Stremio http://127.0.0.1:11470/...) only target the
        // viewer's own machine, so allow them even when allowLocalNetwork (LAN) is false.
        if (!allowLocalNetwork && !isLoopbackHost(host) && isLocalOrMetadataHost(host)) {
            return "";
        }
        return uri.toASCIIString();
    }

    public static boolean isMetadataOrUnspecifiedHost(String host) {
        if (host == null || host.isBlank()) return true;
        String h = unwrapHost(host);
        if ("0.0.0.0".equals(h) || "169.254.169.254".equals(h) || "metadata.google.internal".equals(h)
                || h.endsWith(".internal")) {
            return true;
        }
        try {
            if (Character.isDigit(h.charAt(0)) || h.indexOf(':') >= 0) {
                InetAddress addr = InetAddress.getByName(h);
                return addr.isAnyLocalAddress() || addr.isLinkLocalAddress();
            }
        } catch (Throwable ignored) {}
        return false;
    }

    public static boolean isLoopbackHost(String host) {
        if (host == null || host.isBlank()) return false;
        String h = unwrapHost(host);
        if ("localhost".equals(h) || h.endsWith(".localhost") || "127.0.0.1".equals(h) || "::1".equals(h)) {
            return true;
        }
        try {
            if (Character.isDigit(h.charAt(0)) || h.indexOf(':') >= 0) {
                InetAddress addr = InetAddress.getByName(h);
                return addr.isLoopbackAddress();
            }
        } catch (Throwable ignored) {}
        return false;
    }

    private static String unwrapHost(String host) {
        String h = host.trim().toLowerCase(Locale.ROOT);
        if (h.startsWith("[") && h.endsWith("]") && h.length() > 2) {
            h = h.substring(1, h.length() - 1);
        }
        return h;
    }

    public static boolean isLocalOrMetadataHost(String host) {
        String h = unwrapHost(host);
        if ("localhost".equals(h) || h.endsWith(".localhost") || h.endsWith(".local") || h.endsWith(".internal")
                || "127.0.0.1".equals(h) || "0.0.0.0".equals(h) || "::1".equals(h)
                || "169.254.169.254".equals(h)) {
            return true;
        }
        try {
            // Fast syntactic IP literal checks (avoids DNS blocking on main thread)
            if (Character.isDigit(h.charAt(0)) || h.indexOf(':') >= 0) {
                InetAddress addr = InetAddress.getByName(h);
                return addr.isAnyLocalAddress() || addr.isLoopbackAddress()
                        || addr.isLinkLocalAddress() || addr.isSiteLocalAddress();
            }
        } catch (Throwable ignored) {}
        return false;
    }

    public static String shortDisplay(String url, int maxChars) {
        if (url == null || url.isEmpty()) return "No Media Loaded";
        String clean = url.replaceFirst("^https?://(www\\\\.)?", "");
        if (clean.length() <= maxChars) return clean;
        if (maxChars <= 4) return clean.substring(0, Math.min(clean.length(), maxChars));
        return clean.substring(0, maxChars - 3) + "...";
    }
}
"""

# 7. Network & Codec Helpers
FILES["com/thenest/lib/net/NestNet.java"] = """package com.thenest.lib.net;

import io.netty.buffer.ByteBuf;
import net.minecraft.core.BlockPos;
import net.minecraft.network.Utf8String;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.level.ChunkPos;
import net.neoforged.neoforge.network.PacketDistributor;

public final class NestNet {
    private NestNet() {}

    public static StreamCodec<ByteBuf, String> boundedUtf8(int maxChars) {
        return new StreamCodec<>() {
            @Override
            public String decode(ByteBuf buf) {
                return Utf8String.read(buf, maxChars);
            }

            @Override
            public void encode(ByteBuf buf, String value) {
                String safe = value == null ? "" : value;
                if (safe.length() > maxChars) {
                    safe = safe.substring(0, maxChars);
                }
                Utf8String.write(buf, safe, maxChars);
            }
        };
    }

    public static void sendToPlayer(ServerPlayer player, CustomPacketPayload payload) {
        if (player != null) {
            PacketDistributor.sendToPlayer(player, payload);
        }
    }

    public static void sendToTrackingChunk(ServerLevel level, BlockPos pos, CustomPacketPayload payload) {
        if (level != null && pos != null) {
            PacketDistributor.sendToPlayersTrackingChunk(level, ChunkPos.containing(pos), payload);
        }
    }

    public static void sendToPlayersNear(ServerLevel level, BlockPos pos, double radius, CustomPacketPayload payload) {
        if (level != null && pos != null) {
            PacketDistributor.sendToPlayersNear(level, null,
                    pos.getX() + 0.5, pos.getY() + 0.5, pos.getZ() + 0.5, radius, payload);
        }
    }
}
"""

# 8. Client Network Helper (isolated client class)
FILES["com/thenest/lib/client/NestClientNet.java"] = """package com.thenest.lib.client;

import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.neoforged.neoforge.client.network.ClientPacketDistributor;

public final class NestClientNet {
    private NestClientNet() {}

    public static void sendToServer(CustomPacketPayload payload) {
        ClientPacketDistributor.sendToServer(payload);
    }
}
"""

# 9. Sleek Dark UI Theme & Drawing Helpers (MC 26.3 GuiGraphicsExtractor)
FILES["com/thenest/lib/client/ui/NestTheme.java"] = """package com.thenest.lib.client.ui;

import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphicsExtractor;

public final class NestTheme {
    public static final int BG = 0xEE111318;
    public static final int SURFACE = 0xFF181B23;
    public static final int SURFACE_ALT = 0xFF202430;
    public static final int SURFACE_HOVER = 0xFF2A3040;
    public static final int INPUT_BG = 0xFF0D0F14;
    public static final int DIVIDER = 0xFF2B3140;
    public static final int ACCENT = 0xFFE5A93C;
    public static final int ACCENT_BTN = 0xFFB88022;
    public static final int ACCENT_HOVER = 0xFFD4962A;
    public static final int GREEN = 0xFF1E8E4E;
    public static final int GREEN_HOVER = 0xFF24A85C;
    public static final int RED = 0xFF9E2B2B;
    public static final int RED_HOVER = 0xFFC03838;
    public static final int TEXT = 0xFFF3F4F6;
    public static final int MUTED = 0xFF9CA3AF;

    private NestTheme() {}

    public static void drawPanel(GuiGraphicsExtractor g, int x, int y, int w, int h) {
        g.fill(x, y, x + w, y + h, BG);
        g.fill(x, y, x + w, y + 1, DIVIDER);
        g.fill(x, y + h - 1, x + w, y + h, DIVIDER);
        g.fill(x, y, x + 1, y + h, DIVIDER);
        g.fill(x + w - 1, y, x + w, y + h, DIVIDER);
    }

    public static void drawHeader(GuiGraphicsExtractor g, Font font, int x, int y, int w, int h, String title, String subtitle) {
        g.fill(x + 1, y + 1, x + w - 1, y + h, SURFACE);
        g.fill(x + 1, y + h, x + w - 1, y + h + 1, DIVIDER);
        g.fill(x + 9, y + 8, x + 11, y + h - 8, ACCENT);
        g.text(font, title, x + 16, y + 7, TEXT, false);
        if (subtitle != null && !subtitle.isEmpty()) {
            g.text(font, subtitle, x + 16, y + 17, MUTED, false);
        }
    }

    public static void drawInputBoxFrame(GuiGraphicsExtractor g, int x, int y, int w, int h, boolean focused) {
        g.fill(x, y, x + w, y + h, INPUT_BG);
        g.fill(x, y + h, x + w, y + h + 1, focused ? ACCENT : DIVIDER);
    }

    public static void drawPill(GuiGraphicsExtractor g, Font font, int x, int y, int w, int h, String label, int bgCol, int fgCol) {
        g.fill(x, y, x + w, y + h, bgCol);
        String clipped = font.plainSubstrByWidth(label, Math.max(4, w - 6));
        int tx = x + (w - font.width(clipped)) / 2;
        int ty = y + (h - 8) / 2;
        g.text(font, clipped, tx, ty, fgCol, false);
    }
}
"""

# 10. Reusable Dark-Theme UI Widgets (Button, Toggle, Slider)
FILES["com/thenest/lib/client/ui/NestWidgets.java"] = """package com.thenest.lib.client.ui;

import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.components.AbstractWidget;
import net.minecraft.client.gui.narration.NarrationElementOutput;
import net.minecraft.client.input.MouseButtonEvent;
import net.minecraft.network.chat.Component;

import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import java.util.function.IntConsumer;
import java.util.function.IntSupplier;

public final class NestWidgets {
    public static final int STYLE_NEUTRAL = 0;
    public static final int STYLE_ACCENT = 1;
    public static final int STYLE_OK = 2;
    public static final int STYLE_DANGER = 3;

    private NestWidgets() {}

    public static final class NestButton extends AbstractWidget {
        private final Font font;
        private String label;
        private int style;
        private final Runnable onPress;

        public NestButton(Font font, int x, int y, int w, int h, String label, int style, Runnable onPress) {
            super(x, y, w, h, Component.literal(label));
            this.font = font;
            this.label = label;
            this.style = style;
            this.onPress = onPress;
        }

        public void setLabelAndStyle(String label, int style) {
            this.label = label;
            this.style = style;
        }

        @Override
        public void onClick(MouseButtonEvent event, boolean doubleClick) {
            if (this.active && this.onPress != null) {
                this.onPress.run();
            }
        }

        @Override
        protected void extractWidgetRenderState(GuiGraphicsExtractor g, int mouseX, int mouseY, float partialTick) {
            int x = getX(), y = getY(), w = getWidth(), h = getHeight();
            boolean hov = this.active && this.isHoveredOrFocused();
            int bg = switch (style) {
                case STYLE_ACCENT -> hov ? NestTheme.ACCENT_HOVER : NestTheme.ACCENT_BTN;
                case STYLE_OK -> hov ? NestTheme.GREEN_HOVER : NestTheme.GREEN;
                case STYLE_DANGER -> hov ? NestTheme.RED_HOVER : NestTheme.RED;
                default -> hov ? NestTheme.SURFACE_HOVER : NestTheme.SURFACE_ALT;
            };
            if (!this.active) bg = 0xFF171A21;
            g.fill(x, y, x + w, y + h, bg);
            if (hov) {
                g.fill(x, y, x + w, y + 1, NestTheme.ACCENT);
                g.fill(x, y + h - 1, x + w, y + h, NestTheme.ACCENT);
            }
            int fg = this.active ? NestTheme.TEXT : NestTheme.MUTED;
            String text = font.plainSubstrByWidth(label, Math.max(4, w - 6));
            g.text(font, text, x + (w - font.width(text)) / 2, y + (h - 8) / 2, fg, false);
        }

        @Override
        protected void updateWidgetNarration(NarrationElementOutput narration) {
            this.defaultButtonNarrationText(narration);
        }
    }

    public static final class NestToggle extends AbstractWidget {
        private final Font font;
        private final String prefix;
        private final BooleanSupplier getter;
        private final Consumer<Boolean> setter;

        public NestToggle(Font font, int x, int y, int w, int h, String prefix, BooleanSupplier getter, Consumer<Boolean> setter) {
            super(x, y, w, h, Component.literal(prefix));
            this.font = font;
            this.prefix = prefix;
            this.getter = getter;
            this.setter = setter;
        }

        @Override
        public void onClick(MouseButtonEvent event, boolean doubleClick) {
            if (this.active && setter != null) {
                setter.accept(!getter.getAsBoolean());
            }
        }

        @Override
        protected void extractWidgetRenderState(GuiGraphicsExtractor g, int mouseX, int mouseY, float partialTick) {
            int x = getX(), y = getY(), w = getWidth(), h = getHeight();
            boolean on = getter.getAsBoolean();
            boolean hov = this.active && this.isHoveredOrFocused();
            g.fill(x, y, x + w, y + h, hov ? NestTheme.SURFACE_HOVER : NestTheme.SURFACE_ALT);
            g.fill(x, y, x + 2, y + h, on ? NestTheme.GREEN_HOVER : NestTheme.DIVIDER);
            String state = on ? "ON" : "OFF";
            g.text(font, prefix, x + 6, y + (h - 8) / 2, NestTheme.TEXT, false);
            g.text(font, state, x + w - font.width(state) - 5, y + (h - 8) / 2,
                    on ? NestTheme.GREEN_HOVER : NestTheme.MUTED, false);
        }

        @Override
        protected void updateWidgetNarration(NarrationElementOutput narration) {
            this.defaultButtonNarrationText(narration);
        }
    }

    public static final class NestIntSlider extends AbstractWidget {
        private final Font font;
        private final String labelPrefix;
        private final String unitSuffix;
        private final int minVal;
        private final int maxVal;
        private int value;
        private final IntConsumer onChange;

        public NestIntSlider(Font font, int x, int y, int w, int h,
                             String labelPrefix, String unitSuffix,
                             int minVal, int maxVal, int initial, IntConsumer onChange) {
            super(x, y, w, h, Component.literal(labelPrefix));
            this.font = font;
            this.labelPrefix = labelPrefix;
            this.unitSuffix = unitSuffix;
            this.minVal = minVal;
            this.maxVal = Math.max(minVal + 1, maxVal);
            this.value = clamp(initial);
            this.onChange = onChange;
        }

        private int clamp(int v) {
            return Math.max(minVal, Math.min(maxVal, v));
        }

        public int getValue() {
            return value;
        }

        public void setValueSilent(int v) {
            this.value = clamp(v);
        }

        private void updateFromMouse(double mouseX) {
            double ratio = (mouseX - (getX() + 2.0)) / Math.max(1.0, getWidth() - 4.0);
            ratio = Math.max(0.0, Math.min(1.0, ratio));
            int next = clamp((int) Math.round(minVal + ratio * (maxVal - minVal)));
            if (next != this.value) {
                this.value = next;
                if (onChange != null) onChange.accept(next);
            }
        }

        @Override
        public void onClick(MouseButtonEvent event, boolean doubleClick) {
            if (this.active) updateFromMouse(event.x());
        }

        @Override
        protected void onDrag(MouseButtonEvent event, double dx, double dy) {
            if (this.active) updateFromMouse(event.x());
        }

        @Override
        protected void extractWidgetRenderState(GuiGraphicsExtractor g, int mouseX, int mouseY, float partialTick) {
            int x = getX(), y = getY(), w = getWidth(), h = getHeight();
            boolean hov = this.active && this.isHoveredOrFocused();
            g.fill(x, y, x + w, y + h, NestTheme.INPUT_BG);
            double frac = (double) (value - minVal) / (double) (maxVal - minVal);
            int fillW = Math.max(2, (int) Math.round(frac * (w - 2)));
            g.fill(x + 1, y + 1, x + 1 + fillW, y + h - 1, hov ? NestTheme.ACCENT_HOVER : NestTheme.ACCENT_BTN);
            g.fill(x + fillW, y + 1, x + fillW + 2, y + h - 1, NestTheme.ACCENT);
            String txt = labelPrefix + value + unitSuffix;
            g.text(font, txt, x + (w - font.width(txt)) / 2, y + (h - 8) / 2, NestTheme.TEXT, true);
        }

        @Override
        protected void updateWidgetNarration(NarrationElementOutput narration) {
            this.defaultButtonNarrationText(narration);
        }
    }
}
"""

# 11. Zero-Copy RenderPearl GL Texture Bridge & Quad Emitter
FILES["com/thenest/lib/client/render/ExternalGlTexture.java"] = """package com.thenest.lib.client.render;

import com.mojang.renderpearl.api.GpuFormat;
import com.mojang.renderpearl.backend.opengl.FrameBufferCache;
import com.mojang.renderpearl.backend.opengl.GlTexture;

/**
 * Wraps a pre-existing OpenGL 2D texture ID (such as a WaterMedia GLEngine frame texture)
 * as a RenderPearl GlTexture without copying pixels or owning the GL object's lifetime.
 */
public final class ExternalGlTexture extends GlTexture {
    public ExternalGlTexture(int usage, String label, int width, int height, int glTexId, FrameBufferCache fboCache) {
        super(usage, label, GpuFormat.RGBA8_UNORM,
                Math.max(1, width), Math.max(1, height), 1, 1, glTexId, fboCache);
    }

    @Override
    public void close() {
        // Deliberately leave this.closed == false so removeViews() will NEVER invoke
        // private destroyImmediately() -> GlStateManager._deleteTexture(glTexId) on external textures.
    }
}
"""

FILES["com/thenest/lib/client/render/GlTextureSlot.java"] = """package com.thenest.lib.client.render;

import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.renderpearl.api.GpuFormat;
import com.mojang.renderpearl.api.device.GpuDevice;
import com.mojang.renderpearl.api.textures.FilterMode;
import com.mojang.renderpearl.api.textures.GpuTexture;
import com.mojang.renderpearl.api.textures.GpuTextureView;
import com.mojang.renderpearl.backend.opengl.GlTexture;
import com.mojang.renderpearl.frontend.FrontendGpuDevice;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.texture.AbstractTexture;
import net.minecraft.resources.Identifier;
import org.lwjgl.opengl.GL11C;
import org.lwjgl.opengl.GL30C;

import java.lang.reflect.Field;

/**
 * Reusable Minecraft AbstractTexture slot registered once under a stable Identifier.
 * Binds an external OpenGL texture ID at zero CPU/VRAM copy cost when OpenGL RenderPearl is active,
 * and seamlessly falls back to a GPU-to-GPU FBO blit if wrapping is unavailable.
 */
public final class GlTextureSlot extends AbstractTexture {
    private static Field frontendBackendField;
    private static boolean lookupAttempted;

    private final Identifier id;
    private int currentGlId = -1;
    private int currentW = -1;
    private int currentH = -1;
    private boolean registered = false;

    private GpuTexture fallbackCopyTex = null;
    private GpuTextureView fallbackCopyView = null;
    private int fallbackW = 0;
    private int fallbackH = 0;
    private int copyFbo = 0;
    private boolean forceFboFallback = false;

    public GlTextureSlot(Identifier id) {
        this.id = id;
        this.sampler = RenderSystem.getSamplerCache().getClampToEdge(FilterMode.LINEAR);
    }

    public Identifier id() {
        return id;
    }

    public void ensureRegistered() {
        if (!registered) {
            Minecraft.getInstance().getTextureManager().register(id, this);
            registered = true;
        }
    }

    public void bindExternal(int glTexId, int width, int height) {
        ensureRegistered();
        if (glTexId <= 0 || width <= 0 || height <= 0) return;

        if (!forceFboFallback) {
            if (glTexId == currentGlId && width == currentW && height == currentH && this.textureView != null) {
                return;
            }
            try {
                GpuDevice dev = RenderSystem.getDevice();
                if (this.textureView != null) {
                    this.textureView.close();
                    this.textureView = null;
                }
                ExternalGlTexture ext = new ExternalGlTexture(
                        GpuTexture.USAGE_TEXTURE_BINDING | GpuTexture.USAGE_COPY_SRC,
                        id.toString(), width, height, glTexId, null);
                GpuTextureView view = dev.createTextureView(ext);
                this.texture = ext;
                this.textureView = view;
                this.sampler = RenderSystem.getSamplerCache().getClampToEdge(FilterMode.LINEAR);
                this.currentGlId = glTexId;
                this.currentW = width;
                this.currentH = height;
                return;
            } catch (Throwable t) {
                forceFboFallback = true;
            }
        }

        // Pure-GPU FBO copy fallback (zero CPU readback)
        gpuBlitCopy(glTexId, width, height);
    }

    private void gpuBlitCopy(int srcGlId, int w, int h) {
        GpuDevice dev = RenderSystem.getDevice();
        if (fallbackCopyTex == null || fallbackW != w || fallbackH != h) {
            if (fallbackCopyView != null) {
                fallbackCopyView.close();
                fallbackCopyView = null;
            }
            if (fallbackCopyTex != null) {
                fallbackCopyTex.close();
                fallbackCopyTex = null;
            }
            fallbackCopyTex = dev.createTexture(id::toString,
                    GpuTexture.USAGE_TEXTURE_BINDING | GpuTexture.USAGE_COPY_DST | GpuTexture.USAGE_RENDER_ATTACHMENT,
                    GpuFormat.RGBA8_UNORM, w, h, 1, 1);
            fallbackCopyView = dev.createTextureView(fallbackCopyTex);
            fallbackW = w;
            fallbackH = h;
            this.texture = fallbackCopyTex;
            this.textureView = fallbackCopyView;
            this.sampler = RenderSystem.getSamplerCache().getClampToEdge(FilterMode.LINEAR);
        }
        if (fallbackCopyTex instanceof GlTexture dstGl) {
            if (copyFbo == 0) {
                copyFbo = GL30C.glGenFramebuffers();
            }
            int prevReadFbo = GL11C.glGetInteger(GL30C.GL_READ_FRAMEBUFFER_BINDING);
            int prevTex = GL11C.glGetInteger(GL11C.GL_TEXTURE_BINDING_2D);
            GL30C.glBindFramebuffer(GL30C.GL_READ_FRAMEBUFFER, copyFbo);
            GL30C.glFramebufferTexture2D(GL30C.GL_READ_FRAMEBUFFER, GL30C.GL_COLOR_ATTACHMENT0, GL11C.GL_TEXTURE_2D, srcGlId, 0);
            GL11C.glBindTexture(GL11C.GL_TEXTURE_2D, dstGl.glId());
            GL11C.glCopyTexSubImage2D(GL11C.GL_TEXTURE_2D, 0, 0, 0, 0, 0, w, h);
            GL11C.glBindTexture(GL11C.GL_TEXTURE_2D, prevTex);
            GL30C.glBindFramebuffer(GL30C.GL_READ_FRAMEBUFFER, prevReadFbo);
        }
    }

    @Override
    public void close() {
        if (this.textureView != null && this.textureView != this.fallbackCopyView) {
            this.textureView.close();
        }
        this.textureView = null;
        this.texture = null;

        if (fallbackCopyView != null) {
            fallbackCopyView.close();
            fallbackCopyView = null;
        }
        if (fallbackCopyTex != null) {
            fallbackCopyTex.close();
            fallbackCopyTex = null;
        }
        if (copyFbo != 0) {
            GL30C.glDeleteFramebuffers(copyFbo);
            copyFbo = 0;
        }
        currentGlId = -1;
        currentW = -1;
        currentH = -1;
    }

    public void unregister() {
        if (registered) {
            registered = false;
            Minecraft.getInstance().getTextureManager().release(id);
        } else {
            close();
        }
    }
}
"""

FILES["com/thenest/lib/client/render/NestRender.java"] = """package com.thenest.lib.client.render;

import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.blaze3d.vertex.VertexConsumer;
import net.minecraft.client.renderer.texture.OverlayTexture;

public final class NestRender {
    private NestRender() {}

    public static void vertex(PoseStack.Pose pose, VertexConsumer vc,
                              float x, float y, float z,
                              int argb, float u, float v, int light,
                              float nx, float ny, float nz) {
        vc.addVertex(pose, x, y, z)
                .setColor(argb)
                .setUv(u, v)
                .setOverlay(OverlayTexture.NO_OVERLAY)
                .setLight(light)
                .setNormal(pose, nx, ny, nz);
    }

    public static void emitQuadXY(PoseStack.Pose pose, VertexConsumer vc,
                                  float x0, float y0, float x1, float y1, float z,
                                  float u0, float v0, float u1, float v1,
                                  int argb, int light, float nz) {
        vertex(pose, vc, x0, y1, z, argb, u0, v0, light, 0f, 0f, nz);
        vertex(pose, vc, x0, y0, z, argb, u0, v1, light, 0f, 0f, nz);
        vertex(pose, vc, x1, y0, z, argb, u1, v1, light, 0f, 0f, nz);
        vertex(pose, vc, x1, y1, z, argb, u1, v0, light, 0f, 0f, nz);
    }
}
"""

FILES["com/thenest/lib/client/render/StreamingGlTexture.java"] = """package com.thenest.lib.client.render;

import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.renderpearl.api.GpuFormat;
import com.mojang.renderpearl.api.device.GpuDevice;
import com.mojang.renderpearl.api.textures.FilterMode;
import com.mojang.renderpearl.api.textures.GpuTexture;
import com.mojang.renderpearl.backend.opengl.GlTexture;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.texture.AbstractTexture;
import net.minecraft.resources.Identifier;
import org.lwjgl.opengl.GL11C;
import org.lwjgl.opengl.GL12C;
import org.lwjgl.opengl.GL15C;
import org.lwjgl.opengl.GL21C;
import org.lwjgl.system.MemoryUtil;

import java.nio.ByteBuffer;

/**
 * High-performance streaming RGBA texture backed by RenderPearl GlTexture +
 * double-buffered OpenGL Pixel Buffer Objects (PBO) for non-blocking DMA frame uploads.
 */
public final class StreamingGlTexture extends AbstractTexture {
    private final Identifier id;
    private final Object lock = new Object();

    private ByteBuffer stagingBuf;
    private int pendingW = 0;
    private int pendingH = 0;
    private boolean dirty = false;

    private int gpuW = 0;
    private int gpuH = 0;
    private final int[] pbos = new int[2];
    private int pboIndex = 0;
    private boolean registered = false;

    public StreamingGlTexture(Identifier id) {
        this.id = id;
        this.sampler = RenderSystem.getSamplerCache().getClampToEdge(FilterMode.LINEAR);
    }

    public Identifier id() {
        return id;
    }

    public int width() {
        return gpuW;
    }

    public int height() {
        return gpuH;
    }

    public void ensureRegistered() {
        if (!registered) {
            Minecraft.getInstance().getTextureManager().register(id, this);
            registered = true;
        }
    }

    /**
     * Thread-safe staging from decoder thread (zero per-frame heap allocation after first frame).
     */
    public void pushRgbaBytes(byte[] rgba, int width, int height) {
        if (rgba == null || width <= 0 || height <= 0) return;
        int needed = width * height * 4;
        if (rgba.length < needed) return;

        synchronized (lock) {
            if (stagingBuf == null || stagingBuf.capacity() < needed) {
                if (stagingBuf != null) MemoryUtil.memFree(stagingBuf);
                stagingBuf = MemoryUtil.memAlloc(needed);
            }
            stagingBuf.clear();
            stagingBuf.put(rgba, 0, needed);
            stagingBuf.flip();
            pendingW = width;
            pendingH = height;
            dirty = true;
        }
    }

    /**
     * Called on the Render Thread. Performs ZERO GPU work unless a new frame has been staged.
     */
    public boolean uploadIfDirty() {
        ensureRegistered();
        synchronized (lock) {
            if (!dirty || stagingBuf == null || pendingW <= 0 || pendingH <= 0) {
                return gpuW > 0 && gpuH > 0;
            }
            int w = pendingW;
            int h = pendingH;
            int byteSize = w * h * 4;

            if (this.texture == null || gpuW != w || gpuH != h) {
                releaseGpuObjectsOnly();
                GpuDevice dev = RenderSystem.getDevice();
                this.texture = dev.createTexture(
                        id::toString,
                        GpuTexture.USAGE_TEXTURE_BINDING | GpuTexture.USAGE_COPY_DST,
                        GpuFormat.RGBA8_UNORM,
                        w, h, 1, 1);
                this.textureView = dev.createTextureView(this.texture);
                this.sampler = RenderSystem.getSamplerCache().getClampToEdge(FilterMode.LINEAR);
                gpuW = w;
                gpuH = h;
                pbos[0] = GL15C.glGenBuffers();
                pbos[1] = GL15C.glGenBuffers();
            }

            if (this.texture instanceof GlTexture glTex) {
                int prevTex = GL11C.glGetInteger(GL11C.GL_TEXTURE_BINDING_2D);
                int prevPbo = GL11C.glGetInteger(GL21C.GL_PIXEL_UNPACK_BUFFER_BINDING);
                int prevRowLen = GL11C.glGetInteger(GL11C.GL_UNPACK_ROW_LENGTH);
                int prevAlign = GL11C.glGetInteger(GL11C.GL_UNPACK_ALIGNMENT);

                pboIndex = (pboIndex + 1) & 1;
                int activePbo = pbos[pboIndex];

                GL11C.glBindTexture(GL11C.GL_TEXTURE_2D, glTex.glId());
                GL11C.glPixelStorei(GL11C.GL_UNPACK_ROW_LENGTH, 0);
                GL11C.glPixelStorei(GL11C.GL_UNPACK_ALIGNMENT, 4);
                GL15C.glBindBuffer(GL21C.GL_PIXEL_UNPACK_BUFFER, activePbo);
                GL15C.glBufferData(GL21C.GL_PIXEL_UNPACK_BUFFER, byteSize, GL15C.GL_STREAM_DRAW);
                GL15C.glBufferSubData(GL21C.GL_PIXEL_UNPACK_BUFFER, 0L, stagingBuf);
                GL11C.glTexSubImage2D(GL11C.GL_TEXTURE_2D, 0, 0, 0, w, h,
                        GL11C.GL_RGBA, GL11C.GL_UNSIGNED_BYTE, 0L);

                GL15C.glBindBuffer(GL21C.GL_PIXEL_UNPACK_BUFFER, prevPbo);
                GL11C.glPixelStorei(GL11C.GL_UNPACK_ROW_LENGTH, prevRowLen);
                GL11C.glPixelStorei(GL11C.GL_UNPACK_ALIGNMENT, prevAlign);
                GL11C.glBindTexture(GL11C.GL_TEXTURE_2D, prevTex);
            }
            dirty = false;
            return true;
        }
    }

    private void releaseGpuObjectsOnly() {
        for (int i = 0; i < 2; i++) {
            if (pbos[i] != 0) {
                GL15C.glDeleteBuffers(pbos[i]);
                pbos[i] = 0;
            }
        }
        if (this.textureView != null) {
            this.textureView.close();
            this.textureView = null;
        }
        if (this.texture != null) {
            this.texture.close();
            this.texture = null;
        }
        gpuW = 0;
        gpuH = 0;
    }

    @Override
    public void close() {
        synchronized (lock) {
            releaseGpuObjectsOnly();
            if (stagingBuf != null) {
                MemoryUtil.memFree(stagingBuf);
                stagingBuf = null;
            }
            dirty = false;
        }
    }

    public void unregister() {
        if (registered) {
            registered = false;
            Minecraft.getInstance().getTextureManager().release(id);
        } else {
            close();
        }
    }
}
"""

FILES["com/thenest/lib/client/media/NestSpatialAudioPlayer.java"] = """package com.thenest.lib.client.media;

import com.thenest.lib.NestLibMod;
import com.thenest.lib.util.NestMath;
import net.minecraft.client.Minecraft;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.phys.Vec3;
import org.lwjgl.openal.AL;
import org.lwjgl.openal.AL10;
import org.lwjgl.openal.ALC;
import org.lwjgl.openal.ALC10;
import org.lwjgl.openal.EXTThreadLocalContext;
import org.lwjgl.system.MemoryUtil;

import java.nio.ByteBuffer;
import java.util.ArrayDeque;
import java.util.Queue;

/**
 * Pure LWJGL OpenAL 3D spatial PCM streaming player (16-bit signed PCM).
 */
public final class NestSpatialAudioPlayer implements AutoCloseable {
    private static final int BUFFER_COUNT = 10;

    private final int sampleRate;
    private final int channels;
    private final int alFormat;
    private final Object lock = new Object();

    private int sourceId = 0;
    private int[] allBuffers;
    private final Queue<Integer> freeBuffers = new ArrayDeque<>();
    private ByteBuffer stagingPcm;
    private boolean released = false;
    private boolean audioDisabled = false;
    private boolean paused = false;

    public NestSpatialAudioPlayer(int sampleRate, int channels) {
        this.sampleRate = sampleRate;
        this.channels = channels;
        this.alFormat = channels == 1 ? AL10.AL_FORMAT_MONO16 : AL10.AL_FORMAT_STEREO16;
    }

    private void ensureInitOnAudioThread() {
        if (sourceId != 0 || released || audioDisabled) return;
        try {
            try {
                AL.getCapabilities();
            } catch (IllegalStateException missingCaps) {
                long ctx = ALC10.alcGetCurrentContext();
                if (ctx == 0L) {
                    try {
                        ctx = EXTThreadLocalContext.alcGetThreadContext();
                        if (ctx != 0L) EXTThreadLocalContext.alcSetThreadContext(ctx);
                    } catch (Throwable ignored) {}
                }
                if (ctx != 0L) {
                    long dev = ALC10.alcGetContextsDevice(ctx);
                    if (dev != 0L) AL.createCapabilities(ALC.createCapabilities(dev));
                }
            }
            sourceId = AL10.alGenSources();
            if (sourceId == 0) {
                audioDisabled = true;
                NestLibMod.LOGGER.warn("[NestAudio] OpenAL alGenSources returned 0; muting screen audio safely.");
                return;
            }
            allBuffers = new int[BUFFER_COUNT];
            for (int i = 0; i < BUFFER_COUNT; i++) {
                int b = AL10.alGenBuffers();
                allBuffers[i] = b;
                freeBuffers.add(b);
            }
            AL10.alSourcei(sourceId, AL10.AL_SOURCE_RELATIVE, AL10.AL_FALSE);
            AL10.alSourcef(sourceId, AL10.AL_ROLLOFF_FACTOR, 1.0f);
        } catch (Throwable t) {
            audioDisabled = true;
            sourceId = 0;
            NestLibMod.LOGGER.warn("[NestAudio] OpenAL unavailable on audio thread ({}); continuing video-only.", t.getMessage());
        }
    }

    public void pushPcm(byte[] pcm, int lengthBytes) {
        if (pcm == null || lengthBytes <= 0 || released || audioDisabled) return;
        synchronized (lock) {
            if (released || audioDisabled) return;
            ensureInitOnAudioThread();
            if (audioDisabled || sourceId == 0) return;
            try {
                reclaimProcessed();

                if (freeBuffers.isEmpty()) {
                    // Backpressure slightly if audio thread ran ahead
                    try {
                        lock.wait(12L);
                    } catch (InterruptedException ignored) {
                        Thread.currentThread().interrupt();
                        return;
                    }
                    reclaimProcessed();
                    if (freeBuffers.isEmpty()) return;
                }

                int bufId = freeBuffers.poll();
                if (stagingPcm == null || stagingPcm.capacity() < lengthBytes) {
                    if (stagingPcm != null) MemoryUtil.memFree(stagingPcm);
                    stagingPcm = MemoryUtil.memAlloc(Math.max(lengthBytes, 32768));
                }
                stagingPcm.clear();
                stagingPcm.put(pcm, 0, lengthBytes);
                stagingPcm.flip();

                AL10.alBufferData(bufId, alFormat, stagingPcm, sampleRate);
                AL10.alSourceQueueBuffers(sourceId, bufId);

                int state = AL10.alGetSourcei(sourceId, AL10.AL_SOURCE_STATE);
                if (!paused && state != AL10.AL_PLAYING) {
                    AL10.alSourcePlay(sourceId);
                }
            } catch (Throwable t) {
                audioDisabled = true;
                NestLibMod.LOGGER.warn("[NestAudio] OpenAL playback error ({}); continuing video-only.", t.getMessage());
            }
        }
    }

    private void reclaimProcessed() {
        if (sourceId == 0) return;
        int processed = AL10.alGetSourcei(sourceId, AL10.AL_BUFFERS_PROCESSED);
        while (processed > 0) {
            int unqueued = AL10.alSourceUnqueueBuffers(sourceId);
            freeBuffers.add(unqueued);
            processed--;
        }
    }

    public void updateSpatialAndGain(Vec3 listenerPos, double sx, double sy, double sz,
                                     int minDist, int maxDist, int screenVolPct, boolean muted) {
        synchronized (lock) {
            if (sourceId == 0 || released) return;
            reclaimProcessed();

            AL10.alSource3f(sourceId, AL10.AL_POSITION, (float) sx, (float) sy, (float) sz);
            AL10.alSourcef(sourceId, AL10.AL_REFERENCE_DISTANCE, Math.max(1.0f, minDist));
            AL10.alSourcef(sourceId, AL10.AL_MAX_DISTANCE, Math.max(minDist + 2.0f, maxDist));

            float gain = 0.0f;
            if (!muted && listenerPos != null && screenVolPct > 0) {
                double dx = sx - listenerPos.x;
                double dy = sy - listenerPos.y;
                double dz = sz - listenerPos.z;
                double dist = Math.sqrt(dx * dx + dy * dy + dz * dz);
                if (dist < maxDist) {
                    float distGain = dist <= minDist ? 1.0f
                            : (float) (1.0 - (dist - minDist) / Math.max(1.0, (double) (maxDist - minDist)));
                    distGain = distGain * distGain; // smooth quadratic cinematic curve
                    Minecraft mc = Minecraft.getInstance();
                    float mcMaster = mc.options.getSoundSourceVolume(SoundSource.MASTER);
                    float mcRecord = mc.options.getSoundSourceVolume(SoundSource.RECORDS);
                    gain = NestMath.clampF((screenVolPct / 100.0f) * mcMaster * mcRecord * distGain, 0.0f, 1.0f);
                }
            }
            AL10.alSourcef(sourceId, AL10.AL_GAIN, gain);
        }
    }

    public void setPaused(boolean p) {
        synchronized (lock) {
            if (this.paused == p || sourceId == 0 || released) return;
            this.paused = p;
            if (p) {
                AL10.alSourcePause(sourceId);
            } else if (AL10.alGetSourcei(sourceId, AL10.AL_BUFFERS_QUEUED) > 0) {
                AL10.alSourcePlay(sourceId);
            }
        }
    }

    public void flush() {
        synchronized (lock) {
            if (sourceId == 0 || released) return;
            AL10.alSourceStop(sourceId);
            int queued = AL10.alGetSourcei(sourceId, AL10.AL_BUFFERS_QUEUED);
            while (queued > 0) {
                int b = AL10.alSourceUnqueueBuffers(sourceId);
                freeBuffers.add(b);
                queued--;
            }
        }
    }

    @Override
    public void close() {
        synchronized (lock) {
            if (released) return;
            released = true;
            if (sourceId != 0) {
                AL10.alSourceStop(sourceId);
                int queued = AL10.alGetSourcei(sourceId, AL10.AL_BUFFERS_QUEUED);
                while (queued > 0) {
                    AL10.alSourceUnqueueBuffers(sourceId);
                    queued--;
                }
                AL10.alDeleteSources(sourceId);
                sourceId = 0;
            }
            if (allBuffers != null) {
                for (int b : allBuffers) {
                    if (b != 0) AL10.alDeleteBuffers(b);
                }
                allBuffers = null;
            }
            freeBuffers.clear();
            if (stagingPcm != null) {
                MemoryUtil.memFree(stagingPcm);
                stagingPcm = null;
            }
            lock.notifyAll();
        }
    }
}
"""

FILES["com/thenest/lib/client/media/NestImageDecoder.java"] = """package com.thenest.lib.client.media;

import org.w3c.dom.NamedNodeMap;
import org.w3c.dom.Node;

import javax.imageio.ImageIO;
import javax.imageio.ImageReader;
import javax.imageio.metadata.IIOMetadata;
import javax.imageio.stream.ImageInputStream;
import java.awt.AlphaComposite;
import java.awt.Color;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;

/**
 * Pure-Java low-memory image and animated GIF decoder with downscaling & RAM caps.
 */
public final class NestImageDecoder {
    private static final int MAX_DOWNLOAD_BYTES = 24 * 1024 * 1024;
    private static final int MAX_GIF_RAM_BYTES = 48 * 1024 * 1024;
    private static final HttpClient HTTP = HttpClient.newBuilder()
            .followRedirects(HttpClient.Redirect.NORMAL)
            .connectTimeout(Duration.ofSeconds(6))
            .build();

    public record DecodedMedia(boolean isImage, int width, int height,
                               List<byte[]> framesRgba, int[] delaysMs, long totalDurationMs) {}

    public record ProbeInfo(String resolvedUrl, String contentType, boolean looksLikeImage) {}

    private NestImageDecoder() {}

    public static ProbeInfo probe(String url) {
        String lower = url.toLowerCase();
        boolean extImage = lower.matches(".*\\\\.(png|jpe?g|gif|bmp)(\\\\?.*)?$");
        try {
            HttpRequest head = HttpRequest.newBuilder(URI.create(url))
                    .method("HEAD", HttpRequest.BodyPublishers.noBody())
                    .timeout(Duration.ofSeconds(5))
                    .header("User-Agent", "Mozilla/5.0 NestScreens/1.0")
                    .build();
            HttpResponse<Void> resp = HTTP.send(head, HttpResponse.BodyHandlers.discarding());
            String ctype = resp.headers().firstValue("content-type").orElse("").toLowerCase();
            boolean imgType = ctype.startsWith("image/") && !ctype.contains("webp") && !ctype.contains("avif");
            return new ProbeInfo(resp.uri().toString(), ctype, imgType || (ctype.isEmpty() && extImage));
        } catch (Throwable ignored) {
            return new ProbeInfo(url, "", extImage);
        }
    }

    public static DecodedMedia downloadAndDecode(String url, int capW, int capH) throws Exception {
        HttpRequest req = HttpRequest.newBuilder(URI.create(url))
                .GET()
                .timeout(Duration.ofSeconds(12))
                .header("User-Agent", "Mozilla/5.0 NestScreens/1.0")
                .build();
        HttpResponse<byte[]> resp = HTTP.send(req, HttpResponse.BodyHandlers.ofByteArray());
        if (resp.statusCode() < 200 || resp.statusCode() >= 300) {
            throw new IllegalStateException("HTTP " + resp.statusCode());
        }
        byte[] raw = resp.body();
        if (raw == null || raw.length == 0 || raw.length > MAX_DOWNLOAD_BYTES) {
            throw new IllegalStateException("Empty or >24MB image");
        }

        boolean isGif = raw.length >= 6 && raw[0] == 'G' && raw[1] == 'I' && raw[2] == 'F';
        if (isGif) {
            return decodeGif(raw, capW, capH);
        }
        BufferedImage img = ImageIO.read(new ByteArrayInputStream(raw));
        if (img == null) {
            return new DecodedMedia(false, 0, 0, List.of(), new int[0], 0L);
        }
        int[] target = fitBounds(img.getWidth(), img.getHeight(), capW, capH);
        BufferedImage scaled = scaleToArgb(img, target[0], target[1]);
        byte[] rgba = toRgbaBytes(scaled);
        return new DecodedMedia(true, target[0], target[1], List.of(rgba), new int[]{1000}, 0L);
    }

    private static DecodedMedia decodeGif(byte[] raw, int capW, int capH) throws Exception {
        try (InputStream is = new ByteArrayInputStream(raw);
             ImageInputStream iis = ImageIO.createImageInputStream(is)) {
            Iterator<ImageReader> readers = ImageIO.getImageReadersByFormatName("gif");
            if (!readers.hasNext()) throw new IllegalStateException("No GIF reader");
            ImageReader reader = readers.next();
            try {
                reader.setInput(iis);
                int count = reader.getNumImages(true);
                if (count <= 0) throw new IllegalStateException("Empty GIF");

                // Determine full logical screen bounds from stream metadata or frame 0
                BufferedImage first = reader.read(0);
                int logicalW = first.getWidth();
                int logicalH = first.getHeight();
                IIOMetadata streamMeta = reader.getStreamMetadata();
                if (streamMeta != null) {
                    Node root = streamMeta.getAsTree(streamMeta.getNativeMetadataFormatName());
                    for (Node c = root.getFirstChild(); c != null; c = c.getNextSibling()) {
                        if ("LogicalScreenDescriptor".equals(c.getNodeName())) {
                            NamedNodeMap attrs = c.getAttributes();
                            logicalW = Math.max(logicalW, parseAttr(attrs, "logicalScreenWidth", logicalW));
                            logicalH = Math.max(logicalH, parseAttr(attrs, "logicalScreenHeight", logicalH));
                        }
                    }
                }

                int[] fitted = fitBounds(logicalW, logicalH, capW, capH);
                int outW = fitted[0], outH = fitted[1];
                // Cap per-frame dimensions so decoded GIF frames fit comfortably inside MAX_GIF_RAM_BYTES
                long perFrameBytes = (long) outW * outH * 4L;
                if (perFrameBytes * count > MAX_GIF_RAM_BYTES && count > 1) {
                    double shrink = Math.sqrt((double) MAX_GIF_RAM_BYTES / (double) (perFrameBytes * count));
                    outW = Math.max(32, (int) Math.floor(outW * shrink));
                    outH = Math.max(32, (int) Math.floor(outH * shrink));
                }

                BufferedImage canvas = new BufferedImage(logicalW, logicalH, BufferedImage.TYPE_INT_ARGB);
                BufferedImage prevSnapshot = null;
                Graphics2D cg = canvas.createGraphics();

                List<byte[]> frames = new ArrayList<>(Math.min(count, 240));
                int[] delays = new int[count];
                long totalDur = 0L;

                for (int i = 0; i < count; i++) {
                    BufferedImage frame = (i == 0) ? first : reader.read(i);
                    int x = 0, y = 0, delayMs = 100;
                    String disposal = "none";
                    IIOMetadata meta = reader.getImageMetadata(i);
                    if (meta != null) {
                        Node root = meta.getAsTree(meta.getNativeMetadataFormatName());
                        for (Node c = root.getFirstChild(); c != null; c = c.getNextSibling()) {
                            if ("ImageDescriptor".equals(c.getNodeName())) {
                                NamedNodeMap a = c.getAttributes();
                                x = parseAttr(a, "imageLeftPosition", 0);
                                y = parseAttr(a, "imageTopPosition", 0);
                            } else if ("GraphicControlExtension".equals(c.getNodeName())) {
                                NamedNodeMap a = c.getAttributes();
                                int cs = parseAttr(a, "delayTime", 10);
                                delayMs = Math.max(20, cs * 10);
                                Node dm = a.getNamedItem("disposalMethod");
                                if (dm != null) disposal = dm.getNodeValue();
                            }
                        }
                    }

                    if ("restoreToPrevious".equals(disposal)) {
                        prevSnapshot = copyImage(canvas);
                    }
                    cg.setComposite(AlphaComposite.SrcOver);
                    cg.drawImage(frame, x, y, null);

                    BufferedImage outImg = (outW == logicalW && outH == logicalH) ? canvas : scaleToArgb(canvas, outW, outH);
                    frames.add(toRgbaBytes(outImg));
                    delays[i] = delayMs;
                    totalDur += delayMs;

                    if ("restoreToBackgroundColor".equals(disposal)) {
                        cg.setComposite(AlphaComposite.Clear);
                        cg.fillRect(x, y, frame.getWidth(), frame.getHeight());
                    } else if ("restoreToPrevious".equals(disposal) && prevSnapshot != null) {
                        cg.setComposite(AlphaComposite.Src);
                        cg.drawImage(prevSnapshot, 0, 0, null);
                    }
                }
                cg.dispose();
                return new DecodedMedia(true, outW, outH, frames, delays, totalDur);
            } finally {
                reader.dispose();
            }
        }
    }

    private static BufferedImage copyImage(BufferedImage src) {
        BufferedImage dst = new BufferedImage(src.getWidth(), src.getHeight(), BufferedImage.TYPE_INT_ARGB);
        Graphics2D g = dst.createGraphics();
        g.drawImage(src, 0, 0, null);
        g.dispose();
        return dst;
    }

    private static int parseAttr(NamedNodeMap a, String key, int def) {
        if (a == null) return def;
        Node n = a.getNamedItem(key);
        if (n == null) return def;
        try { return Integer.parseInt(n.getNodeValue()); } catch (NumberFormatException ignored) { return def; }
    }

    private static int[] fitBounds(int w, int h, int capW, int capH) {
        if (w <= capW && h <= capH) return new int[]{Math.max(1, w), Math.max(1, h)};
        double scale = Math.min((double) capW / w, (double) capH / h);
        return new int[]{Math.max(2, (int) Math.round(w * scale)), Math.max(2, (int) Math.round(h * scale))};
    }

    private static BufferedImage scaleToArgb(BufferedImage src, int w, int h) {
        if (src.getWidth() == w && src.getHeight() == h && src.getType() == BufferedImage.TYPE_INT_ARGB) {
            return src;
        }
        BufferedImage dst = new BufferedImage(w, h, BufferedImage.TYPE_INT_ARGB);
        Graphics2D g = dst.createGraphics();
        g.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BILINEAR);
        g.drawImage(src, 0, 0, w, h, null);
        g.dispose();
        return dst;
    }

    private static byte[] toRgbaBytes(BufferedImage img) {
        int w = img.getWidth();
        int h = img.getHeight();
        int[] argb = img.getRGB(0, 0, w, h, null, 0, w);
        byte[] rgba = new byte[w * h * 4];
        for (int i = 0; i < argb.length; i++) {
            int p = argb[i];
            int o = i * 4;
            rgba[o]     = (byte) ((p >> 16) & 0xFF);
            rgba[o + 1] = (byte) ((p >> 8) & 0xFF);
            rgba[o + 2] = (byte) (p & 0xFF);
            rgba[o + 3] = (byte) ((p >> 24) & 0xFF);
        }
        return rgba;
    }
}
"""

FILES["com/thenest/lib/client/media/NestMediaToolInstaller.java"] = """package com.thenest.lib.client.media;

import com.thenest.lib.NestLibMod;
import net.neoforged.fml.loading.FMLPaths;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.Duration;
import java.util.Locale;
import java.util.concurrent.CompletableFuture;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * Lightweight on-demand manager for client video decoding binaries (ffmpeg, ffprobe, yt-dlp).
 * Reuses system PATH binaries if present; otherwise caches OS-specific binaries once under
 * config/nest_lib/bin/ without bloating mod jars or Git repositories.
 */
public final class NestMediaToolInstaller {
    private static final Path BIN_DIR = FMLPaths.CONFIGDIR.get().resolve("nest_lib").resolve("bin");
    private static final String YT_DLP_WIN = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe";
    private static final String YT_DLP_LINUX = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp";
    private static final String YT_DLP_MAC = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp_macos";
    private static final String FFMPEG_WIN_ZIP = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-lgpl-shared.zip";

    private static volatile CompletableFuture<Boolean> ffmpegFuture;
    private static volatile CompletableFuture<Boolean> ytdlpFuture;

    private NestMediaToolInstaller() {}

    public static boolean isWindows() {
        return System.getProperty("os.name", "").toLowerCase(Locale.ROOT).contains("win");
    }

    public static String ffmpegExeName() { return isWindows() ? "ffmpeg.exe" : "ffmpeg"; }
    public static String ffprobeExeName() { return isWindows() ? "ffprobe.exe" : "ffprobe"; }
    public static String ytdlpExeName() { return isWindows() ? "yt-dlp.exe" : "yt-dlp"; }

    public static String findTool(String exeName) {
        Path cached = BIN_DIR.resolve(exeName);
        if (Files.isRegularFile(cached)) {
            return cached.toAbsolutePath().toString();
        }
        String pathEnv = System.getenv("PATH");
        if (pathEnv != null) {
            String sep = isWindows() ? ";" : ":";
            for (String entry : pathEnv.split(sep)) {
                if (entry.isBlank()) continue;
                Path cand = Path.of(entry.trim(), exeName);
                if (Files.isRegularFile(cand)) {
                    return cand.toAbsolutePath().toString();
                }
            }
        }
        return null;
    }

    public static boolean areCoreToolsReady() {
        return findTool(ffmpegExeName()) != null && findTool(ffprobeExeName()) != null;
    }

    public static boolean isYtDlpReady() {
        return findTool(ytdlpExeName()) != null;
    }

    public static synchronized CompletableFuture<Boolean> ensureToolsAsync(boolean needYtDlp) {
        CompletableFuture<Boolean> ff = ensureFfmpegAsync();
        if (!needYtDlp) return ff;
        CompletableFuture<Boolean> yt = ensureYtDlpAsync();
        return ff.thenCombine(yt, (a, b) -> a);
    }

    private static synchronized CompletableFuture<Boolean> ensureFfmpegAsync() {
        if (areCoreToolsReady()) return CompletableFuture.completedFuture(true);
        if (ffmpegFuture != null && !ffmpegFuture.isDone()) return ffmpegFuture;
        ffmpegFuture = CompletableFuture.supplyAsync(() -> {
            try {
                if (!isWindows()) {
                    NestLibMod.LOGGER.warn("[NestMediaTools] ffmpeg not found in PATH on non-Windows OS.");
                    return false;
                }
                Files.createDirectories(BIN_DIR);
                HttpClient client = HttpClient.newBuilder()
                        .followRedirects(HttpClient.Redirect.NORMAL)
                        .connectTimeout(Duration.ofSeconds(15))
                        .build();
                NestLibMod.LOGGER.info("[NestMediaTools] Downloading lightweight FFmpeg LGPL binaries to {}...", BIN_DIR);
                Path tmpZip = BIN_DIR.resolve("ffmpeg.zip.part");
                downloadToFile(client, FFMPEG_WIN_ZIP, tmpZip);
                extractBinFolder(tmpZip, BIN_DIR);
                Files.deleteIfExists(tmpZip);
                return areCoreToolsReady();
            } catch (Throwable t) {
                NestLibMod.LOGGER.warn("[NestMediaTools] FFmpeg setup failed: {}", t.getMessage());
                return false;
            }
        });
        return ffmpegFuture;
    }

    private static synchronized CompletableFuture<Boolean> ensureYtDlpAsync() {
        if (isYtDlpReady()) return CompletableFuture.completedFuture(true);
        if (ytdlpFuture != null && !ytdlpFuture.isDone()) return ytdlpFuture;
        ytdlpFuture = CompletableFuture.supplyAsync(() -> {
            try {
                Files.createDirectories(BIN_DIR);
                HttpClient client = HttpClient.newBuilder()
                        .followRedirects(HttpClient.Redirect.NORMAL)
                        .connectTimeout(Duration.ofSeconds(15))
                        .build();
                NestLibMod.LOGGER.info("[NestMediaTools] Downloading yt-dlp to {}...", BIN_DIR);
                String os = System.getProperty("os.name", "").toLowerCase(Locale.ROOT);
                String url = os.contains("win") ? YT_DLP_WIN : (os.contains("mac") ? YT_DLP_MAC : YT_DLP_LINUX);
                Path out = BIN_DIR.resolve(ytdlpExeName());
                downloadToFile(client, url, out);
                out.toFile().setExecutable(true);
                return isYtDlpReady();
            } catch (Throwable t) {
                NestLibMod.LOGGER.warn("[NestMediaTools] yt-dlp setup failed: {}", t.getMessage());
                return false;
            }
        });
        return ytdlpFuture;
    }

    private static void downloadToFile(HttpClient client, String url, Path dest) throws IOException, InterruptedException {
        Path part = dest.resolveSibling(dest.getFileName() + ".dl");
        HttpRequest req = HttpRequest.newBuilder(URI.create(url))
                .GET()
                .timeout(Duration.ofMinutes(4))
                .header("User-Agent", "NestScreens/1.0")
                .build();
        HttpResponse<Path> resp = client.send(req, HttpResponse.BodyHandlers.ofFile(part));
        if (resp.statusCode() < 200 || resp.statusCode() >= 300) {
            Files.deleteIfExists(part);
            throw new IOException("HTTP " + resp.statusCode() + " from " + url);
        }
        Files.move(part, dest, StandardCopyOption.REPLACE_EXISTING);
    }

    private static void extractBinFolder(Path zipPath, Path targetBinDir) throws IOException {
        try (InputStream fis = Files.newInputStream(zipPath);
             ZipInputStream zis = new ZipInputStream(fis)) {
            ZipEntry entry;
            byte[] buf = new byte[65536];
            while ((entry = zis.getNextEntry()) != null) {
                if (entry.isDirectory()) continue;
                String name = entry.getName().replace('\\\\', '/');
                int binIdx = name.indexOf("/bin/");
                if (binIdx < 0) continue;
                String fileName = name.substring(binIdx + 5);
                if (fileName.isEmpty() || fileName.contains("/")) continue;
                String lower = fileName.toLowerCase(Locale.ROOT);
                if (!lower.endsWith(".exe") && !lower.endsWith(".dll")) continue;
                if ("ffplay.exe".equals(lower)) continue;

                Path out = targetBinDir.resolve(fileName);
                try (OutputStream os = Files.newOutputStream(out)) {
                    int n;
                    while ((n = zis.read(buf)) > 0) {
                        os.write(buf, 0, n);
                    }
                }
            }
        }
    }
}
"""


def build():
    if os.path.exists(WORK):
        shutil.rmtree(WORK)
    os.makedirs(SRC_DIR, exist_ok=True)
    os.makedirs(CLS_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(OUT_JAR), exist_ok=True)

    java_files = []
    for rel, content in FILES.items():
        p = os.path.join(SRC_DIR, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        java_files.append(p)

    # Full NeoForge + MC + LWJGL compile classpath
    cp_jars = [MC_PATCHED, NF_UNIV]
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
    print(f"Compiling {len(java_files)} source files for nest_lib...")
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print("STDOUT:", res.stdout)
        print("STDERR:", res.stderr)
        raise SystemExit(res.returncode)

    lang_override = json.dumps({"title.multiplayer.other": "The Nest"}, indent=2) + "\n"

    with zipfile.ZipFile(OUT_JAR, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("META-INF/neoforge.mods.toml", MODS_TOML)
        for lang_code in ("en_us", "en_gb", "pt_pt", "pt_br"):
            zf.writestr(f"assets/minecraft/lang/{lang_code}.json", lang_override)
        for root, _dirs, files in os.walk(CLS_DIR):
            for fn in files:
                full = os.path.join(root, fn)
                arc = os.path.relpath(full, CLS_DIR).replace("\\", "/")
                zf.write(full, arc)

    shutil.rmtree(WORK, ignore_errors=True)
    print(f"Built {OUT_JAR} ({os.path.getsize(OUT_JAR):,} bytes)")


if __name__ == "__main__":
    build()
