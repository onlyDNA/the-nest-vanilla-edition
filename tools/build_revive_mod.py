import glob
import json
import math
import os
import shutil
import subprocess
import zipfile

ROOT = r"c:\Users\katen\Desktop\Minecraft Modpack"
WORK = os.path.join(ROOT, "scratch", "revive_build")
SRC_DIR = os.path.join(WORK, "src")
CLS_DIR = os.path.join(WORK, "classes")

JAVAC = r"C:\Users\katen\.jdks\openjdk-26.0.1\bin\javac.exe"
LIB_ROOT = r"C:\Users\katen\curseforge\minecraft\Install\libraries"
MC_PATCHED = os.path.join(LIB_ROOT, r"net\neoforged\minecraft-client-patched\26.3.0.103\minecraft-client-patched-26.3.0.103.jar")
NF_UNIV = os.path.join(LIB_ROOT, r"net\neoforged\neoforge\26.3.0.103\neoforge-26.3.0.103-universal.jar")

if os.path.exists(WORK):
    shutil.rmtree(WORK)
os.makedirs(SRC_DIR, exist_ok=True)
os.makedirs(CLS_DIR, exist_ok=True)

FILES = {}

MODS_TOML = """modLoader = "javafml"
loaderVersion = "[1,)"
license = "All Rights Reserved"

[[mods]]
modId = "nest_revive"
version = "1.0.0"
displayName = "The Nest Revive"
authors = "The Nest"
description = '''Players enter a wounded bleedout state on the ground before dying, allowing teammates to revive them in danger before the Corpse mod spawns their corpse.'''

[[dependencies.nest_revive]]
modId = "neoforge"
type = "required"
versionRange = "[26.3,)"
ordering = "NONE"
side = "BOTH"

[[dependencies.nest_revive]]
modId = "minecraft"
type = "required"
versionRange = "[26.3]"
ordering = "NONE"
side = "BOTH"

[[dependencies.nest_revive]]
modId = "player_animation_library"
type = "optional"
versionRange = "[1.2.0,)"
ordering = "AFTER"
side = "CLIENT"

[[accessTransformers]]
file="META-INF/accesstransformer.cfg"
"""

ACCESS_TRANSFORMER_CFG = """public net.minecraft.client.Camera setPosition(DDD)V
"""

FILES["com/thenest/revive/NestReviveMod.java"] = r"""package com.thenest.revive;

import com.thenest.revive.client.ReviveClient;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.common.Mod;
import net.neoforged.fml.loading.FMLEnvironment;
import net.neoforged.neoforge.network.event.RegisterPayloadHandlersEvent;
import net.neoforged.neoforge.network.registration.PayloadRegistrar;

@Mod(NestReviveMod.MODID)
public class NestReviveMod {
    public static final String MODID = "nest_revive";

    public NestReviveMod(IEventBus modBus) {
        modBus.addListener(this::onRegisterPayloads);
        ReviveServerManager.registerEvents();
        if (FMLEnvironment.getDist() == Dist.CLIENT) {
            ReviveClient.init();
        }
    }

    private void onRegisterPayloads(RegisterPayloadHandlersEvent event) {
        PayloadRegistrar reg = event.registrar("1");
        SyncDownedPayload.registerInto(reg);
        ReviveHoldPayload.registerInto(reg);
    }
}
"""

FILES["com/thenest/revive/SyncDownedPayload.java"] = r"""package com.thenest.revive;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;
import net.neoforged.neoforge.network.handling.IPayloadContext;
import net.neoforged.neoforge.network.registration.PayloadRegistrar;

public record SyncDownedPayload(String encoded) implements CustomPacketPayload {

    public interface ClientHandler {
        void handleSync(String encoded);
    }

    private static volatile ClientHandler clientHandler;

    public static void setClientHandler(ClientHandler handler) {
        clientHandler = handler;
    }

    public static final CustomPacketPayload.Type<SyncDownedPayload> TYPE =
            new CustomPacketPayload.Type<>(Identifier.fromNamespaceAndPath(NestReviveMod.MODID, "sync_downed"));

    public static final StreamCodec<RegistryFriendlyByteBuf, SyncDownedPayload> STREAM_CODEC =
            StreamCodec.of(SyncDownedPayload::encode, SyncDownedPayload::decode);

    private static void encode(RegistryFriendlyByteBuf buf, SyncDownedPayload p) {
        buf.writeUtf(p.encoded() != null ? p.encoded() : "", 16384);
    }

    private static SyncDownedPayload decode(RegistryFriendlyByteBuf buf) {
        return new SyncDownedPayload(buf.readUtf(16384));
    }

    @Override
    public CustomPacketPayload.Type<? extends CustomPacketPayload> type() {
        return TYPE;
    }

    public static void registerInto(PayloadRegistrar reg) {
        reg.playToClient(TYPE, STREAM_CODEC, SyncDownedPayload::handleClient);
    }

    private static void handleClient(SyncDownedPayload payload, IPayloadContext ctx) {
        ctx.enqueueWork(() -> {
            ClientHandler h = clientHandler;
            if (h != null) {
                h.handleSync(payload.encoded());
            }
        });
    }
}
"""

FILES["com/thenest/revive/ReviveHoldPayload.java"] = r"""package com.thenest.revive;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerPlayer;
import net.neoforged.neoforge.network.handling.IPayloadContext;
import net.neoforged.neoforge.network.registration.PayloadRegistrar;

public record ReviveHoldPayload(boolean dragPressed, boolean carryPressed, boolean throwPressed, float throwPower, boolean giveUpHeld) implements CustomPacketPayload {

    public static final CustomPacketPayload.Type<ReviveHoldPayload> TYPE =
            new CustomPacketPayload.Type<>(Identifier.fromNamespaceAndPath(NestReviveMod.MODID, "revive_hold"));

    public static final StreamCodec<RegistryFriendlyByteBuf, ReviveHoldPayload> STREAM_CODEC =
            StreamCodec.of(ReviveHoldPayload::encode, ReviveHoldPayload::decode);

    private static void encode(RegistryFriendlyByteBuf buf, ReviveHoldPayload p) {
        buf.writeBoolean(p.dragPressed());
        buf.writeBoolean(p.carryPressed());
        buf.writeBoolean(p.throwPressed());
        buf.writeFloat(p.throwPower());
        buf.writeBoolean(p.giveUpHeld());
    }

    private static ReviveHoldPayload decode(RegistryFriendlyByteBuf buf) {
        return new ReviveHoldPayload(buf.readBoolean(), buf.readBoolean(), buf.readBoolean(), buf.readFloat(), buf.readBoolean());
    }

    @Override
    public CustomPacketPayload.Type<? extends CustomPacketPayload> type() {
        return TYPE;
    }

    public static void registerInto(PayloadRegistrar reg) {
        reg.playToServer(TYPE, STREAM_CODEC, ReviveHoldPayload::handleServer);
    }

    private static void handleServer(ReviveHoldPayload payload, IPayloadContext ctx) {
        ctx.enqueueWork(() -> {
            if (ctx.player() instanceof ServerPlayer sp) {
                ReviveServerManager.handleClientInput(sp, payload.dragPressed(), payload.carryPressed(), payload.throwPressed(), payload.throwPower(), payload.giveUpHeld());
            }
        });
    }
}
"""

FILES["com/thenest/revive/ReviveServerManager.java"] = r"""package com.thenest.revive;

import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.arguments.StringArgumentType;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.core.particles.DustParticleOptions;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.permissions.PermissionSet;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.damagesource.DamageTypes;
import net.minecraft.world.effect.MobEffectInstance;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.entity.Pose;
import net.minecraft.world.entity.ai.attributes.AttributeInstance;
import net.minecraft.world.entity.ai.attributes.AttributeModifier;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.level.GameType;
import net.minecraft.world.phys.Vec3;
import net.minecraft.world.scores.PlayerTeam;
import net.minecraft.world.scores.Scoreboard;
import net.minecraft.world.scores.Team;
import net.neoforged.bus.api.EventPriority;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.entity.item.ItemTossEvent;
import net.neoforged.neoforge.event.entity.living.LivingChangeTargetEvent;
import net.neoforged.neoforge.event.entity.living.LivingDeathEvent;
import net.neoforged.neoforge.event.entity.living.LivingIncomingDamageEvent;
import net.neoforged.neoforge.event.entity.living.LivingSwapItemsEvent;
import net.neoforged.neoforge.event.entity.player.AttackEntityEvent;
import net.neoforged.neoforge.event.entity.player.PlayerContainerEvent;
import net.neoforged.neoforge.event.entity.player.PlayerEvent;
import net.neoforged.neoforge.event.entity.player.PlayerInteractEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import net.neoforged.neoforge.network.PacketDistributor;

public final class ReviveServerManager {
    public static final int MODE_NONE = 0;
    public static final int MODE_DRAG = 1;
    public static final int MODE_CARRY = 2;

    private static final Identifier NO_STEP_MOD_ID = Identifier.fromNamespaceAndPath(NestReviveMod.MODID, "no_step_up");
    private static final AttributeModifier NO_STEP_MOD = new AttributeModifier(NO_STEP_MOD_ID, -1.0, AttributeModifier.Operation.ADD_MULTIPLIED_TOTAL);
    private static final Identifier CARRY_SLOW_MOD_ID = Identifier.fromNamespaceAndPath(NestReviveMod.MODID, "carry_slow");
    private static final AttributeModifier CARRY_SLOW_MOD = new AttributeModifier(CARRY_SLOW_MOD_ID, -0.38, AttributeModifier.Operation.ADD_MULTIPLIED_TOTAL);
    private static final String CARRY_TEAM_NAME = "nest_revive_carry";

    private static final class DownedEntry {
        final UUID playerId;
        final String playerName;
        final DamageSource fatalSource;
        int bleedoutTicks;
        final int maxBleedoutTicks;
        int reviveTicks;
        final int maxReviveTicks;
        int graceTicks;
        int giveUpTicks;
        String activeReviverName = "";
        UUID draggerId = null;
        String draggerName = "";
        int holdMode = MODE_NONE;
        double dragX = 0.0;
        double dragY = 0.0;
        double dragZ = 0.0;
        int throwSeq = 0;
        double throwVx = 0.0;
        double throwVy = 0.0;
        double throwVz = 0.0;
        int throwProtectTicks = 0;
        String prevTeamName = null;
        int carrierMoveHoldTicks = 0;
        boolean carrierMoving = false;

        DownedEntry(UUID playerId, String playerName, DamageSource fatalSource, int maxBleedoutTicks, int maxReviveTicks, int graceTicks) {
            this.playerId = playerId;
            this.playerName = playerName;
            this.fatalSource = fatalSource;
            this.bleedoutTicks = maxBleedoutTicks;
            this.maxBleedoutTicks = maxBleedoutTicks;
            this.reviveTicks = 0;
            this.maxReviveTicks = maxReviveTicks;
            this.graceTicks = graceTicks;
            this.giveUpTicks = 0;
        }
    }

    private static final Map<UUID, DownedEntry> DOWNED = new ConcurrentHashMap<>();
    private static final Set<UUID> BYPASS_DEATH = ConcurrentHashMap.newKeySet();
    private static final Set<UUID> GIVEUP_HOLDING = ConcurrentHashMap.newKeySet();

    private static volatile int cfgBleedoutTicks = 120 * 20;
    private static volatile int cfgReviveTicks = 70;
    private static volatile double cfgReviveRange = 3.2;
    private static volatile int cfgGraceTicks = 30;
    private static volatile int cfgDamagePenaltyTicks = 60;
    private static volatile float cfgReviveHealth = 6.0F;
    private static volatile int tickCounter = 0;
    private static volatile boolean configLoaded = false;

    private ReviveServerManager() {}

    public static void registerEvents() {
        ensureConfigLoaded();
        NeoForge.EVENT_BUS.addListener(EventPriority.HIGH, ReviveServerManager::onLivingDeath);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onIncomingDamage);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onMobChangeTarget);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onAttackEntity);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onLeftClickBlock);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onRightClickBlock);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onRightClickItem);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onEntityInteract);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onSwapItems);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onContainerOpen);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onItemToss);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onPlayerJoin);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onPlayerLogout);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onServerTick);
        NeoForge.EVENT_BUS.addListener(ReviveServerManager::onRegisterCommands);
    }

    private static synchronized void ensureConfigLoaded() {
        if (configLoaded) return;
        configLoaded = true;
        Path p = Paths.get("config", "nest_revive.properties");
        try {
            if (!Files.exists(p)) {
                Files.createDirectories(p.getParent());
                String def = "# The Nest Revive Configuration\n"
                        + "bleedout_seconds=120\n"
                        + "revive_seconds=3.5\n"
                        + "revive_range=3.2\n"
                        + "post_down_grace_seconds=1.5\n"
                        + "damage_bleed_penalty_seconds=3.0\n"
                        + "revive_health=6.0\n";
                Files.writeString(p, def, StandardCharsets.UTF_8);
            } else {
                Properties props = new Properties();
                try (var in = Files.newInputStream(p)) {
                    props.load(in);
                }
                cfgBleedoutTicks = Math.max(100, (int) Math.round(Double.parseDouble(props.getProperty("bleedout_seconds", "120")) * 20.0));
                cfgReviveTicks = Math.max(20, (int) Math.round(Double.parseDouble(props.getProperty("revive_seconds", "3.5")) * 20.0));
                cfgReviveRange = Math.max(1.8, Double.parseDouble(props.getProperty("revive_range", "3.2")));
                cfgGraceTicks = Math.max(10, (int) Math.round(Double.parseDouble(props.getProperty("post_down_grace_seconds", "1.5")) * 20.0));
                cfgDamagePenaltyTicks = Math.max(0, (int) Math.round(Double.parseDouble(props.getProperty("damage_bleed_penalty_seconds", "3.0")) * 20.0));
                cfgReviveHealth = Math.max(2.0F, Math.min(20.0F, Float.parseFloat(props.getProperty("revive_health", "6.0"))));
            }
        } catch (Exception ignored) {}
    }

    private static void setNoStepUp(ServerPlayer sp, boolean enabled) {
        if (sp == null) return;
        AttributeInstance attr = sp.getAttribute(Attributes.STEP_HEIGHT);
        if (attr == null) return;
        if (enabled) {
            if (!attr.hasModifier(NO_STEP_MOD_ID)) {
                attr.addTransientModifier(NO_STEP_MOD);
            }
        } else {
            attr.removeModifier(NO_STEP_MOD_ID);
        }
    }

    private static void setCarrySlow(ServerPlayer sp, boolean enabled) {
        if (sp == null) return;
        AttributeInstance attr = sp.getAttribute(Attributes.MOVEMENT_SPEED);
        if (attr == null) return;
        if (enabled) {
            if (!attr.hasModifier(CARRY_SLOW_MOD_ID)) {
                attr.addTransientModifier(CARRY_SLOW_MOD);
            }
        } else {
            attr.removeModifier(CARRY_SLOW_MOD_ID);
        }
    }

    public static boolean isDowned(UUID uuid) {
        return DOWNED.containsKey(uuid);
    }

    private static void onLivingDeath(LivingDeathEvent event) {
        if (!(event.getEntity() instanceof ServerPlayer sp)) return;
        UUID id = sp.getUUID();
        if (BYPASS_DEATH.remove(id)) {
            return; // Real death allowed -> Corpse mod receives LivingDeathEvent cleanly
        }
        GameType gm = sp.gameMode();
        if (gm == GameType.CREATIVE || gm == GameType.SPECTATOR) {
            return;
        }
        DamageSource src = event.getSource();
        if (src.is(DamageTypes.GENERIC_KILL)) {
            cleanupDownedState(sp);
            return;
        }
        if (src.is(DamageTypes.FELL_OUT_OF_WORLD) && sp.getY() < sp.level().getMinY() - 8) {
            cleanupDownedState(sp);
            return;
        }
        if (DOWNED.containsKey(id)) {
            event.setCanceled(true);
            sp.setHealth(1.0F);
            return;
        }

        // Intercept lethal hit -> put player into Wounded/Downed state before Corpse spawns
        event.setCanceled(true);
        enterDownedState(sp, src);
    }

    private static void enterDownedState(ServerPlayer sp, DamageSource src) {
        MinecraftServer srv = sp.level().getServer();
        if (srv == null) return;
        ensureConfigLoaded();

        sp.setHealth(1.0F);
        sp.clearFire();
        sp.setAirSupply(sp.getMaxAirSupply());
        sp.stopRiding();
        sp.setNoGravity(false);
        sp.closeContainer();
        releaseAnyDraggedBy(srv, sp.getUUID());
        setNoStepUp(sp, true);
        sp.setSprinting(false);
        sp.setForcedPose(Pose.SWIMMING);
        sp.addEffect(new MobEffectInstance(MobEffects.SLOWNESS, cfgBleedoutTicks + 200, 3, true, false, false));
        sp.addEffect(new MobEffectInstance(MobEffects.MINING_FATIGUE, cfgBleedoutTicks + 200, 4, true, false, false));

        // Drop mob aggro so a lone survivor can fight & rescue them
        try {
            for (Mob mob : sp.level().getEntitiesOfClass(Mob.class, sp.getBoundingBox().inflate(32.0))) {
                if (mob.getTarget() == sp) {
                    mob.setTarget(null);
                }
            }
        } catch (Throwable ignored) {}

        DownedEntry entry = new DownedEntry(
                sp.getUUID(),
                sp.getGameProfile().name(),
                src,
                cfgBleedoutTicks,
                cfgReviveTicks,
                cfgGraceTicks
        );
        DOWNED.put(sp.getUUID(), entry);

        sp.level().playSound(null, sp.getX(), sp.getY(), sp.getZ(), SoundEvents.WARDEN_HEARTBEAT, SoundSource.PLAYERS, 1.0F, 0.85F);
        if (sp.level() instanceof ServerLevel sl) {
            sl.sendParticles(ParticleTypes.CRIMSON_SPORE, sp.getX(), sp.getY() + 0.3, sp.getZ(), 18, 0.4, 0.2, 0.4, 0.02);
        }

        String displayName = sp.getDisplayName().getString();
        Component msg = Component.literal("§c[The Nest] §e" + displayName + " §cis wounded on the ground! Hold §6[Shift] §cto revive, §6[F] §cto drag, or §6[Shift+F] §cto carry (§e"
                + (cfgBleedoutTicks / 20) + "s§c)!");
        for (ServerPlayer other : srv.getPlayerList().getPlayers()) {
            other.sendSystemMessage(msg);
        }
        syncAllClients(srv);
    }

    private static void onIncomingDamage(LivingIncomingDamageEvent event) {
        if (!(event.getEntity() instanceof ServerPlayer sp)) return;
        UUID id = sp.getUUID();
        if (BYPASS_DEATH.contains(id)) return;
        DownedEntry entry = DOWNED.get(id);
        if (entry == null) {
            DownedEntry held = findHeldBy(id);
            if (held != null && held.holdMode == MODE_CARRY && event.getAmount() > 0.0F && !event.isCanceled()) {
                MinecraftServer srv = sp.level().getServer();
                if (srv != null) {
                    dropCarriedPlayer(srv, sp, held, false);
                    syncAllClients(srv);
                }
            }
            return;
        }

        if (event.getSource().is(DamageTypes.GENERIC_KILL)) return;

        event.setCanceled(true);
        if (entry.graceTicks > 0 || event.getAmount() <= 0.0F) {
            return;
        }
        entry.graceTicks = 10; // 0.5s i-frames while wounded
        entry.bleedoutTicks -= cfgDamagePenaltyTicks;
        sp.level().playSound(null, sp.getX(), sp.getY(), sp.getZ(), SoundEvents.WARDEN_HEARTBEAT, SoundSource.PLAYERS, 0.7F, 1.3F);
        if (entry.bleedoutTicks <= 0) {
            finishBleedout(sp);
        } else {
            syncAllClients(sp.level().getServer());
        }
    }

    private static void onMobChangeTarget(LivingChangeTargetEvent event) {
        if (event.getNewAboutToBeSetTarget() instanceof ServerPlayer sp && DOWNED.containsKey(sp.getUUID())) {
            event.setNewAboutToBeSetTarget(null);
            event.setCanceled(true);
        }
    }

    private static void onAttackEntity(AttackEntityEvent event) {
        if (DOWNED.containsKey(event.getEntity().getUUID())) {
            event.setCanceled(true);
        }
    }

    private static void onLeftClickBlock(PlayerInteractEvent.LeftClickBlock event) {
        if (DOWNED.containsKey(event.getEntity().getUUID())) {
            event.setCanceled(true);
        }
    }

    private static void onRightClickBlock(PlayerInteractEvent.RightClickBlock event) {
        if (DOWNED.containsKey(event.getEntity().getUUID())) {
            event.setCanceled(true);
        }
    }

    private static void onRightClickItem(PlayerInteractEvent.RightClickItem event) {
        if (DOWNED.containsKey(event.getEntity().getUUID())) {
            event.setCanceled(true);
        }
    }

    private static void setCarryTeam(MinecraftServer srv, ServerPlayer sp, DownedEntry entry, boolean enable) {
        if (srv == null || sp == null) return;
        Scoreboard sb = srv.getScoreboard();
        String key = sp.getScoreboardName();
        if (enable) {
            if (entry != null && entry.prevTeamName == null) {
                PlayerTeam cur = sb.getPlayersTeam(key);
                entry.prevTeamName = (cur != null && !CARRY_TEAM_NAME.equals(cur.getName())) ? cur.getName() : "";
            }
            PlayerTeam carryTeam = sb.getPlayerTeam(CARRY_TEAM_NAME);
            if (carryTeam == null) {
                carryTeam = sb.addPlayerTeam(CARRY_TEAM_NAME);
            }
            if (carryTeam.getCollisionRule() != Team.CollisionRule.NEVER) {
                carryTeam.setCollisionRule(Team.CollisionRule.NEVER);
            }
            if (sb.getPlayersTeam(key) != carryTeam) {
                sb.addPlayerToTeam(key, carryTeam);
            }
        } else {
            PlayerTeam carryTeam = sb.getPlayerTeam(CARRY_TEAM_NAME);
            if (carryTeam != null && sb.getPlayersTeam(key) == carryTeam) {
                sb.removePlayerFromTeam(key, carryTeam);
            }
            if (entry != null && entry.prevTeamName != null) {
                if (!entry.prevTeamName.isEmpty()) {
                    PlayerTeam prev = sb.getPlayerTeam(entry.prevTeamName);
                    if (prev != null) {
                        sb.addPlayerToTeam(key, prev);
                    }
                }
                entry.prevTeamName = null;
            }
        }
    }

    private static void releaseAnyDraggedBy(MinecraftServer srv, UUID draggerId) {
        if (draggerId == null) return;
        for (DownedEntry e : DOWNED.values()) {
            if (draggerId.equals(e.draggerId)) {
                e.draggerId = null;
                e.draggerName = "";
                e.holdMode = MODE_NONE;
                if (srv != null) {
                    ServerPlayer vic = srv.getPlayerList().getPlayer(e.playerId);
                    if (vic != null) {
                        setCarryTeam(srv, vic, e, false);
                        vic.setNoGravity(false);
                    }
                }
            }
        }
        if (srv != null) {
            ServerPlayer dragger = srv.getPlayerList().getPlayer(draggerId);
            if (dragger != null) {
                setNoStepUp(dragger, false);
                setCarrySlow(dragger, false);
                dragger.setForcedPose(null);
                dragger.removeEffect(MobEffects.SLOWNESS);
            }
        }
    }

    private static DownedEntry findHeldBy(UUID draggerId) {
        if (draggerId == null) return null;
        for (DownedEntry e : DOWNED.values()) {
            if (draggerId.equals(e.draggerId)) return e;
        }
        return null;
    }

    private static DownedEntry findNearestDowned(ServerPlayer actor, double maxRange) {
        double bestSq = maxRange * maxRange;
        DownedEntry best = null;
        for (DownedEntry e : DOWNED.values()) {
            if (e.playerId.equals(actor.getUUID())) continue;
            ServerPlayer target = actor.level().getServer().getPlayerList().getPlayer(e.playerId);
            if (target == null || target.level() != actor.level()) continue;
            double dSq = actor.distanceToSqr(target);
            if (dSq <= bestSq) {
                bestSq = dSq;
                best = e;
            }
        }
        return best;
    }

    private static void dropCarriedPlayer(MinecraftServer srv, ServerPlayer carrier, DownedEntry held, boolean inFront) {
        if (srv == null || carrier == null || held == null) return;
        ServerPlayer victim = srv.getPlayerList().getPlayer(held.playerId);
        Vec3 look = carrier.getLookAngle();
        double lx = look.x, lz = look.z;
        double ll = Math.hypot(lx, lz);
        if (ll < 1e-4) { lx = 0.0; lz = 1.0; } else { lx /= ll; lz /= ll; }
        held.draggerId = null;
        held.draggerName = "";
        held.holdMode = MODE_NONE;
        setNoStepUp(carrier, false);
        setCarrySlow(carrier, false);
        carrier.setForcedPose(null);
        carrier.removeEffect(MobEffects.SLOWNESS);
        if (victim != null) {
            setCarryTeam(srv, victim, held, false);
            victim.noPhysics = false;
            victim.setNoGravity(false);
            double dropX = carrier.getX();
            double dropZ = carrier.getZ();
            if (inFront) {
                double candX = carrier.getX() + lx * 1.0;
                double candZ = carrier.getZ() + lz * 1.0;
                BlockPos bp = BlockPos.containing(candX, carrier.getY() + 0.1, candZ);
                if (!carrier.level().getBlockState(bp).isSolid()) {
                    dropX = candX;
                    dropZ = candZ;
                }
            }
            victim.setPos(dropX, carrier.getY(), dropZ);
            victim.setDeltaMovement(Vec3.ZERO);
            victim.resetFallDistance();
            victim.connection.resetPosition();
        }
        carrier.level().playSound(null, carrier.getX(), carrier.getY(), carrier.getZ(), SoundEvents.ARMOR_EQUIP_LEATHER.value(), SoundSource.PLAYERS, 0.8F, 0.85F);
    }

    public static void handleClientInput(ServerPlayer sp, boolean dragPressed, boolean carryPressed, boolean throwPressed, float throwPower, boolean giveUpHeld) {
        UUID actorId = sp.getUUID();
        if (giveUpHeld) GIVEUP_HOLDING.add(actorId);
        else GIVEUP_HOLDING.remove(actorId);

        MinecraftServer srv = sp.level().getServer();
        if (srv == null) return;
        if (DOWNED.containsKey(actorId)) return;
        if (!sp.isAlive() || sp.gameMode() == GameType.SPECTATOR) return;

        DownedEntry held = findHeldBy(actorId);
        boolean changed = false;

        if (carryPressed) {
            if (held != null && held.holdMode == MODE_CARRY) {
                dropCarriedPlayer(srv, sp, held, true);
                changed = true;
            } else {
                DownedEntry targetEntry = held != null ? held : findNearestDowned(sp, cfgReviveRange + 0.8);
                if (targetEntry != null) {
                    releaseAnyDraggedBy(srv, actorId);
                    targetEntry.draggerId = actorId;
                    targetEntry.draggerName = sp.getGameProfile().name();
                    targetEntry.holdMode = MODE_CARRY;
                    targetEntry.reviveTicks = 0;
                    targetEntry.activeReviverName = "";
                    setNoStepUp(sp, false); // Carrier can climb blocks and look around smoothly
                    setCarrySlow(sp, true);
                    sp.removeEffect(MobEffects.SLOWNESS);
                    sp.setSprinting(false);
                    sp.setForcedPose(null);
                    ServerPlayer victim = srv.getPlayerList().getPlayer(targetEntry.playerId);
                    if (victim != null) {
                        setCarryTeam(srv, victim, targetEntry, true);
                        double sx = sp.getX();
                        double sy = sp.getY();
                        double sz = sp.getZ();
                        targetEntry.dragX = sx;
                        targetEntry.dragY = sy;
                        targetEntry.dragZ = sz;
                        victim.setNoGravity(true);
                        victim.setPos(sx, sy, sz);
                        victim.setDeltaMovement(Vec3.ZERO);
                        victim.connection.resetPosition();
                    }
                    sp.level().playSound(null, sp.getX(), sp.getY(), sp.getZ(), SoundEvents.ARMOR_EQUIP_LEATHER.value(), SoundSource.PLAYERS, 0.9F, 1.15F);
                    changed = true;
                }
            }
        } else if (throwPressed && held != null && held.holdMode == MODE_CARRY) {
            float power = Math.max(0.0F, Math.min(1.0F, throwPower));
            if (power <= 0.05F) {
                dropCarriedPlayer(srv, sp, held, true);
                changed = true;
            } else {
                ServerPlayer victim = srv.getPlayerList().getPlayer(held.playerId);
                Vec3 look = sp.getLookAngle();
                double lx = look.x, lz = look.z;
                double ll = Math.hypot(lx, lz);
                if (ll < 1e-4) { lx = 0.0; lz = 1.0; } else { lx /= ll; lz /= ll; }
                double startX = sp.getX() + lx * 0.65;
                double startY = sp.getY() + 1.35;
                double startZ = sp.getZ() + lz * 0.65;
                BlockPos launchPos = BlockPos.containing(startX, startY, startZ);
                if (sp.level().getBlockState(launchPos).isSolid()) {
                    startX = sp.getX();
                    startY = sp.getY() + 1.15;
                    startZ = sp.getZ();
                }
                double baseVy = Math.max(0.36, Math.min(0.52, 0.40 + look.y * 0.14));
                double vx = lx * (0.36 * power);
                double vy = 0.14 + (baseVy - 0.14) * power;
                double vz = lz * (0.36 * power);

            held.draggerId = null;
            held.draggerName = "";
            held.holdMode = MODE_NONE;
            held.dragX = startX;
            held.dragY = startY;
            held.dragZ = startZ;
            held.throwSeq++;
            held.throwVx = vx;
            held.throwVy = vy;
            held.throwVz = vz;
            held.graceTicks = 30;
            held.throwProtectTicks = 25;

            setNoStepUp(sp, false);
            setCarrySlow(sp, false);
            sp.setForcedPose(null);
            sp.removeEffect(MobEffects.SLOWNESS);
            if (victim != null) {
                setCarryTeam(srv, victim, held, false);
                victim.noPhysics = false;
                victim.setNoGravity(false);
                victim.setPos(startX, startY, startZ);
                victim.setDeltaMovement(vx, vy, vz);
                victim.needsSync = true;
                victim.resetFallDistance();
                victim.connection.resetPosition();
            }
            sp.level().playSound(null, sp.getX(), sp.getY(), sp.getZ(), SoundEvents.PLAYER_ATTACK_SWEEP, SoundSource.PLAYERS, 0.9F, (float) (0.72 + 0.25 * power));
            }
            changed = true;
        } else if (dragPressed) {
            if (held != null) {
                held.draggerId = null;
                held.draggerName = "";
                held.holdMode = MODE_NONE;
                setNoStepUp(sp, false);
                setCarrySlow(sp, false);
                sp.setForcedPose(null);
                sp.removeEffect(MobEffects.SLOWNESS);
                ServerPlayer victim = srv.getPlayerList().getPlayer(held.playerId);
                if (victim != null) {
                    setCarryTeam(srv, victim, held, false);
                    victim.noPhysics = false;
                    victim.setNoGravity(false);
                }
                sp.level().playSound(null, sp.getX(), sp.getY(), sp.getZ(), SoundEvents.ARMOR_EQUIP_LEATHER.value(), SoundSource.PLAYERS, 0.7F, 0.8F);
                changed = true;
            } else {
                DownedEntry targetEntry = findNearestDowned(sp, cfgReviveRange + 0.8);
                if (targetEntry != null) {
                    ServerPlayer victim = srv.getPlayerList().getPlayer(targetEntry.playerId);
                    releaseAnyDraggedBy(srv, actorId);
                    targetEntry.draggerId = actorId;
                    targetEntry.draggerName = sp.getGameProfile().name();
                    targetEntry.holdMode = MODE_DRAG;
                    targetEntry.reviveTicks = 0;
                    targetEntry.activeReviverName = "";
                    if (victim != null) {
                        setCarryTeam(srv, victim, targetEntry, false);
                        victim.noPhysics = false;
                        targetEntry.dragX = victim.getX();
                        targetEntry.dragY = victim.getY();
                        targetEntry.dragZ = victim.getZ();
                    }
                    setNoStepUp(sp, true);
                    setCarrySlow(sp, false);
                    sp.removeEffect(MobEffects.SLOWNESS);
                    sp.setSprinting(false);
                    sp.setForcedPose(Pose.CROUCHING);
                    changed = true;
                }
            }
        }

        if (changed) {
            syncAllClients(srv);
        }
    }

    private static void onSwapItems(LivingSwapItemsEvent.Hands event) {
        if (!(event.getEntity() instanceof ServerPlayer sp)) return;
        if (DOWNED.containsKey(sp.getUUID()) || findHeldBy(sp.getUUID()) != null || findNearestDowned(sp, cfgReviveRange + 0.8) != null) {
            event.setCanceled(true);
        }
    }

    private static void onEntityInteract(PlayerInteractEvent.EntityInteract event) {
        if (DOWNED.containsKey(event.getEntity().getUUID())) {
            event.setCanceled(true);
        }
    }

    private static void onContainerOpen(PlayerContainerEvent.Open event) {
        if (event.getEntity() instanceof ServerPlayer sp && DOWNED.containsKey(sp.getUUID())) {
            sp.closeContainer();
        }
    }

    private static void onItemToss(ItemTossEvent event) {
        if (DOWNED.containsKey(event.getPlayer().getUUID())) {
            event.setCanceled(true);
        }
    }

    private static void onPlayerJoin(PlayerEvent.PlayerLoggedInEvent event) {
        if (event.getEntity() instanceof ServerPlayer sp) {
            if (!DOWNED.containsKey(sp.getUUID()) && findHeldBy(sp.getUUID()) == null) {
                setCarryTeam(sp.level().getServer(), sp, null, false);
                setNoStepUp(sp, false);
                setCarrySlow(sp, false);
                sp.noPhysics = false;
                sp.setNoGravity(false);
            }
            syncToPlayer(sp, sp.level().getServer());
        }
    }

    private static void onPlayerLogout(PlayerEvent.PlayerLoggedOutEvent event) {
        if (event.getEntity() instanceof ServerPlayer sp) {
            UUID id = sp.getUUID();
            GIVEUP_HOLDING.remove(id);
            releaseAnyDraggedBy(sp.level().getServer(), id);
            setNoStepUp(sp, false);
            setCarrySlow(sp, false);
            sp.noPhysics = false;
            sp.setNoGravity(false);
            if (DOWNED.containsKey(id)) {
                finishBleedout(sp);
            }
        }
    }

    private static void cleanupDownedState(ServerPlayer sp) {
        DownedEntry removed = DOWNED.remove(sp.getUUID());
        if (removed != null) {
            if (removed.draggerId != null && sp.level().getServer() != null) {
                ServerPlayer dragger = sp.level().getServer().getPlayerList().getPlayer(removed.draggerId);
                if (dragger != null) {
                    setNoStepUp(dragger, false);
                    setCarrySlow(dragger, false);
                    dragger.setForcedPose(null);
                    dragger.removeEffect(MobEffects.SLOWNESS);
                }
            }
            removed.draggerId = null;
            removed.draggerName = "";
            removed.holdMode = MODE_NONE;
        }
        GIVEUP_HOLDING.remove(sp.getUUID());
        setCarryTeam(sp.level().getServer(), sp, removed, false);
        setNoStepUp(sp, false);
        setCarrySlow(sp, false);
        sp.noPhysics = false;
        sp.setNoGravity(false);
        sp.setForcedPose(null);
        sp.removeEffect(MobEffects.SLOWNESS);
        sp.removeEffect(MobEffects.MINING_FATIGUE);
    }

    private static void completeRevive(MinecraftServer srv, ServerPlayer sp, ServerPlayer reviver) {
        cleanupDownedState(sp);
        sp.clearFire();
        sp.setHealth(Math.min(sp.getMaxHealth(), cfgReviveHealth));
        sp.addEffect(new MobEffectInstance(MobEffects.REGENERATION, 80, 1, false, true, true));
        sp.addEffect(new MobEffectInstance(MobEffects.ABSORPTION, 160, 0, false, true, true));
        sp.addEffect(new MobEffectInstance(MobEffects.RESISTANCE, 60, 1, false, true, true));
        sp.addEffect(new MobEffectInstance(MobEffects.FIRE_RESISTANCE, 100, 0, false, false, true));

        sp.level().playSound(null, sp.getX(), sp.getY(), sp.getZ(), SoundEvents.TOTEM_USE, SoundSource.PLAYERS, 0.85F, 1.15F);
        if (sp.level() instanceof ServerLevel sl) {
            sl.sendParticles(new DustParticleOptions(0xFFE09F3E, 1.15F), sp.getX(), sp.getY() + 0.9, sp.getZ(), 14, 0.42, 0.45, 0.42, 0.04);
            sl.sendParticles(new DustParticleOptions(0xFF6BC482, 1.0F), sp.getX(), sp.getY() + 0.9, sp.getZ(), 12, 0.38, 0.40, 0.38, 0.04);
            sl.sendParticles(ParticleTypes.END_ROD, sp.getX(), sp.getY() + 0.95, sp.getZ(), 6, 0.3, 0.35, 0.3, 0.03);
        }

        String revName = reviver != null ? reviver.getDisplayName().getString() : "Admin";
        String vicName = sp.getDisplayName().getString();
        Component msg = Component.literal("§a[The Nest] §e" + revName + " §arevived §e" + vicName + "§a!");
        for (ServerPlayer other : srv.getPlayerList().getPlayers()) {
            other.sendSystemMessage(msg);
        }
        syncAllClients(srv);
    }

    private static void finishBleedout(ServerPlayer sp) {
        MinecraftServer srv = sp.level().getServer();
        DownedEntry entry = DOWNED.remove(sp.getUUID());
        cleanupDownedState(sp);
        if (entry == null) return;

        BYPASS_DEATH.add(sp.getUUID());
        try {
            DamageSource src = entry.fatalSource != null ? entry.fatalSource : sp.damageSources().generic();
            if (sp.level() instanceof ServerLevel sl) {
                sp.hurtServer(sl, src, Float.MAX_VALUE);
            } else {
                sp.setHealth(0.0F);
                sp.die(src);
            }
        } catch (Throwable t) {
            BYPASS_DEATH.remove(sp.getUUID());
            sp.setHealth(0.0F);
        }
        if (srv != null) {
            syncAllClients(srv);
        }
    }

    private static void onServerTick(ServerTickEvent.Post event) {
        MinecraftServer srv = event.getServer();
        tickCounter++;
        if (DOWNED.isEmpty()) return;

        boolean dirty = false;
        List<ServerPlayer> bleedoutDeaths = new ArrayList<>();
        List<ServerPlayer[]> revivals = new ArrayList<>();

        for (DownedEntry entry : DOWNED.values()) {
            ServerPlayer victim = srv.getPlayerList().getPlayer(entry.playerId);
            if (victim == null) continue;

            if (entry.graceTicks > 0) entry.graceTicks--;
            if (entry.throwProtectTicks > 0) {
                entry.throwProtectTicks--;
                victim.connection.resetPosition();
            }
            if (victim.getHealth() > 1.0F) victim.setHealth(1.0F);
            victim.setSprinting(false);
            victim.resetFallDistance();
            setNoStepUp(victim, true);
            if (victim.containerMenu != victim.inventoryMenu) {
                victim.closeContainer();
            }
            Pose desiredVictimPose = (entry.holdMode == MODE_CARRY) ? Pose.STANDING : Pose.SWIMMING;
            if (victim.getForcedPose() != desiredVictimPose) {
                victim.setForcedPose(desiredVictimPose);
            }
            if (victim.getRemainingFireTicks() > 0 && !victim.isInLava()) {
                victim.clearFire();
            }

            // Update active Drag (mode=1) or Shoulder Carry (mode=2)
            if (entry.draggerId != null) {
                ServerPlayer dragger = srv.getPlayerList().getPlayer(entry.draggerId);
                boolean validDragger = dragger != null
                        && dragger.isAlive()
                        && !DOWNED.containsKey(dragger.getUUID())
                        && dragger.gameMode() != GameType.SPECTATOR
                        && dragger.level() == victim.level()
                        && (entry.holdMode == MODE_CARRY || dragger.distanceToSqr(victim) <= 42.25);
                if (!validDragger) {
                    if (dragger != null) {
                        setNoStepUp(dragger, false);
                        setCarrySlow(dragger, false);
                        dragger.setForcedPose(null);
                        dragger.removeEffect(MobEffects.SLOWNESS);
                    }
                    setCarryTeam(srv, victim, entry, false);
                    entry.draggerId = null;
                    entry.draggerName = "";
                    entry.holdMode = MODE_NONE;
                    entry.carrierMoveHoldTicks = 0;
                    entry.carrierMoving = false;
                    victim.noPhysics = false;
                    victim.setNoGravity(false);
                    dirty = true;
                } else if (entry.holdMode == MODE_CARRY) {
                    // Shoulder fireman carry: carry slow attribute + zero forced crouch so carrier legs sit flush
                    setCarryTeam(srv, victim, entry, true);
                    setNoStepUp(dragger, false);
                    setCarrySlow(dragger, true);
                    dragger.removeEffect(MobEffects.SLOWNESS);
                    dragger.setSprinting(false);
                    dragger.setForcedPose(null);
                    double sx = dragger.getX();
                    double sy = dragger.getY();
                    double sz = dragger.getZ();
                    double movedSq = (sx - entry.dragX) * (sx - entry.dragX) + (sz - entry.dragZ) * (sz - entry.dragZ);
                    if (movedSq > 0.000016) {
                        entry.carrierMoveHoldTicks = 4;
                    } else if (entry.carrierMoveHoldTicks > 0) {
                        entry.carrierMoveHoldTicks--;
                    }
                    entry.carrierMoving = entry.carrierMoveHoldTicks > 0;
                    entry.dragX = sx;
                    entry.dragY = sy;
                    entry.dragZ = sz;
                    victim.setNoGravity(true);
                    victim.setPos(sx, sy, sz);
                    victim.setDeltaMovement(Vec3.ZERO);
                    victim.resetFallDistance();
                    dirty = true;
                } else {
                    // Crouched ground drag: neither dragger nor victim can climb blocks
                    setNoStepUp(dragger, true);
                    setCarrySlow(dragger, false);
                    dragger.removeEffect(MobEffects.SLOWNESS);
                    dragger.setSprinting(false);
                    dragger.setForcedPose(Pose.CROUCHING);
                    victim.noPhysics = false;
                    victim.setNoGravity(false);
                    double dx = victim.getX() - dragger.getX();
                    double dz = victim.getZ() - dragger.getZ();
                    double hDist = Math.hypot(dx, dz);
                    if (hDist > 1.45) {
                        double scale = 1.30 / hDist;
                        entry.dragX = dragger.getX() + dx * scale;
                        entry.dragZ = dragger.getZ() + dz * scale;
                    } else if (hDist < 0.05) {
                        Vec3 look = dragger.getLookAngle();
                        double lx = look.x;
                        double lz = look.z;
                        double ll = Math.hypot(lx, lz);
                        if (ll < 1e-4) { lx = 0.0; lz = 1.0; } else { lx /= ll; lz /= ll; }
                        entry.dragX = dragger.getX() - lx * 1.25;
                        entry.dragZ = dragger.getZ() - lz * 1.25;
                    } else {
                        entry.dragX = victim.getX();
                        entry.dragZ = victim.getZ();
                    }
                    entry.dragY = victim.getY();
                    victim.connection.resetPosition();
                    dirty = true;
                }
            }

            // Look for closest healthy reviver holding Shift within range (only when downed player is resting on ground)
            ServerPlayer reviver = null;
            if (entry.holdMode == MODE_NONE) {
                double bestDistSq = cfgReviveRange * cfgReviveRange;
                for (ServerPlayer candidate : srv.getPlayerList().getPlayers()) {
                    if (candidate.getUUID().equals(victim.getUUID())) continue;
                    if (DOWNED.containsKey(candidate.getUUID())) continue;
                    if (!candidate.isAlive() || candidate.gameMode() == GameType.SPECTATOR) continue;
                    if (candidate.level() != victim.level()) continue;
                    if (findHeldBy(candidate.getUUID()) != null) continue;
                    if (!candidate.isShiftKeyDown()) continue;

                    double dSq = candidate.distanceToSqr(victim);
                    if (dSq <= bestDistSq) {
                        bestDistSq = dSq;
                        reviver = candidate;
                    }
                }
            }

            if (reviver != null) {
                entry.activeReviverName = reviver.getGameProfile().name();
                entry.reviveTicks++;
                entry.giveUpTicks = 0;
                if (tickCounter % 10 == 0) {
                    victim.level().playSound(null, victim.getX(), victim.getY(), victim.getZ(),
                            SoundEvents.WARDEN_HEARTBEAT, SoundSource.PLAYERS, 0.55F, 1.0F + (entry.reviveTicks / (float) entry.maxReviveTicks) * 0.45F);
                    if (victim.level() instanceof ServerLevel sl) {
                        sl.sendParticles(new DustParticleOptions(0xFFE09F3E, 0.85F), victim.getX(), victim.getY() + 0.55, victim.getZ(), 3, 0.25, 0.18, 0.25, 0.01);
                        sl.sendParticles(new DustParticleOptions(0xFF6BC482, 0.75F), victim.getX(), victim.getY() + 0.55, victim.getZ(), 2, 0.22, 0.15, 0.22, 0.01);
                    }
                }
                if (entry.reviveTicks >= entry.maxReviveTicks) {
                    revivals.add(new ServerPlayer[] {victim, reviver});
                }
                dirty = true;
            } else {
                if (!entry.activeReviverName.isEmpty()) {
                    entry.activeReviverName = "";
                    dirty = true;
                }
                if (entry.reviveTicks > 0) {
                    entry.reviveTicks = Math.max(0, entry.reviveTicks - 2);
                    dirty = true;
                }

                // Check Give Up hold (Jump / Spacebar for 1.5s)
                if (GIVEUP_HOLDING.contains(victim.getUUID())) {
                    entry.giveUpTicks++;
                    if (entry.giveUpTicks >= 30) {
                        bleedoutDeaths.add(victim);
                        continue;
                    }
                } else {
                    entry.giveUpTicks = 0;
                }

                entry.bleedoutTicks--;
                if (tickCounter % 20 == 0) {
                    if (victim.level() instanceof ServerLevel sl) {
                        sl.sendParticles(ParticleTypes.CRIMSON_SPORE, victim.getX(), victim.getY() + 0.25, victim.getZ(), 4, 0.25, 0.1, 0.25, 0.01);
                    }
                    dirty = true;
                }
                if (entry.bleedoutTicks <= 0) {
                    bleedoutDeaths.add(victim);
                }
            }
        }

        for (ServerPlayer[] pair : revivals) {
            completeRevive(srv, pair[0], pair[1]);
            dirty = false;
        }
        for (ServerPlayer dead : bleedoutDeaths) {
            finishBleedout(dead);
            dirty = false;
        }
        if (dirty || (tickCounter % 4 == 0 && !DOWNED.isEmpty())) {
            syncAllClients(srv);
        }
    }

    private static String encodeAll(MinecraftServer srv) {
        if (DOWNED.isEmpty()) return "";
        StringBuilder sb = new StringBuilder();
        for (DownedEntry entry : DOWNED.values()) {
            ServerPlayer sp = srv.getPlayerList().getPlayer(entry.playerId);
            if (sp == null) continue;
            if (sb.length() > 0) sb.append("\n");
            String dim = sp.level().dimension().identifier().toString();
            sb.append(entry.playerId.toString()).append("|")
                    .append(clean(entry.playerName)).append("|")
                    .append(clean(dim)).append("|")
                    .append(String.format(java.util.Locale.ROOT, "%.2f", sp.getX())).append("|")
                    .append(String.format(java.util.Locale.ROOT, "%.2f", sp.getY())).append("|")
                    .append(String.format(java.util.Locale.ROOT, "%.2f", sp.getZ())).append("|")
                    .append(entry.bleedoutTicks).append("|")
                    .append(entry.maxBleedoutTicks).append("|")
                    .append(entry.reviveTicks).append("|")
                    .append(entry.maxReviveTicks).append("|")
                    .append(clean(entry.activeReviverName)).append("|")
                    .append(entry.draggerId != null ? entry.draggerId.toString() : "").append("|")
                    .append(clean(entry.draggerName)).append("|")
                    .append(String.format(java.util.Locale.ROOT, "%.3f", entry.dragX)).append("|")
                    .append(String.format(java.util.Locale.ROOT, "%.3f", entry.dragY)).append("|")
                    .append(String.format(java.util.Locale.ROOT, "%.3f", entry.dragZ)).append("|")
                    .append(entry.holdMode).append("|")
                    .append(entry.throwSeq).append("|")
                    .append(String.format(java.util.Locale.ROOT, "%.3f", entry.throwVx)).append("|")
                    .append(String.format(java.util.Locale.ROOT, "%.3f", entry.throwVy)).append("|")
                    .append(String.format(java.util.Locale.ROOT, "%.3f", entry.throwVz)).append("|")
                    .append(entry.carrierMoving ? "1" : "0");
        }
        return sb.toString();
    }

    private static String clean(String s) {
        return s == null ? "" : s.replace("|", "").replace("\n", "").replace("\r", "");
    }

    public static void syncAllClients(MinecraftServer srv) {
        if (srv == null) return;
        SyncDownedPayload pkt = new SyncDownedPayload(encodeAll(srv));
        for (ServerPlayer sp : srv.getPlayerList().getPlayers()) {
            try {
                PacketDistributor.sendToPlayer(sp, pkt);
            } catch (Throwable ignored) {}
        }
    }

    public static void syncToPlayer(ServerPlayer sp, MinecraftServer srv) {
        if (sp == null || srv == null) return;
        try {
            PacketDistributor.sendToPlayer(sp, new SyncDownedPayload(encodeAll(srv)));
        } catch (Throwable ignored) {}
    }

    private static void onRegisterCommands(RegisterCommandsEvent event) {
        CommandDispatcher<CommandSourceStack> d = event.getDispatcher();
        d.register(Commands.literal("revive")
                .requires(src -> src.permissions() == PermissionSet.ALL_PERMISSIONS
                        || (src.getPlayer() != null && src.getServer().getPlayerList().isOp(src.getPlayer().nameAndId()))
                        || (src.getPlayer() != null && src.getPlayer().canUseGameMasterBlocks()))
                .executes(ctx -> {
                    ServerPlayer sp = ctx.getSource().getPlayerOrException();
                    if (!DOWNED.containsKey(sp.getUUID())) {
                        ctx.getSource().sendSuccess(() -> Component.literal("§e[The Nest] You are not wounded."), false);
                        return 0;
                    }
                    completeRevive(ctx.getSource().getServer(), sp, sp);
                    return 1;
                })
                .then(Commands.argument("target", StringArgumentType.word())
                        .executes(ctx -> {
                            String tgt = StringArgumentType.getString(ctx, "target");
                            MinecraftServer srv = ctx.getSource().getServer();
                            ServerPlayer tp = srv.getPlayerList().getPlayerByName(tgt);
                            if (tp == null || !DOWNED.containsKey(tp.getUUID())) {
                                ctx.getSource().sendFailure(Component.literal("§c[The Nest] Player '" + tgt + "' is not currently wounded."));
                                return 0;
                            }
                            completeRevive(srv, tp, ctx.getSource().getPlayer());
                            return 1;
                        })));
    }
}
"""

FILES["com/thenest/revive/client/ReviveClient.java"] = r"""package com.thenest.revive.client;

import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.math.Axis;
import com.thenest.revive.ReviveHoldPayload;
import com.thenest.revive.SyncDownedPayload;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import net.minecraft.client.Camera;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.gui.screens.inventory.AbstractContainerScreen;
import net.minecraft.client.player.ClientInput;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.Pose;
import net.minecraft.world.entity.player.Input;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;
import net.neoforged.neoforge.client.event.ClientPlayerNetworkEvent;
import net.neoforged.neoforge.client.event.ClientTickEvent;
import net.neoforged.neoforge.client.event.MovementInputUpdateEvent;
import net.neoforged.neoforge.client.event.RenderFrameEvent;
import net.neoforged.neoforge.client.event.RenderGuiEvent;
import net.neoforged.neoforge.client.event.RenderPlayerEvent;
import net.neoforged.neoforge.client.event.ScreenEvent;
import net.neoforged.neoforge.client.event.ViewportEvent;
import net.neoforged.neoforge.client.network.ClientPacketDistributor;
import net.neoforged.neoforge.common.NeoForge;
import org.joml.Vector3f;
import org.joml.Vector3fc;

public final class ReviveClient {
    public static final int MODE_NONE = 0;
    public static final int MODE_DRAG = 1;
    public static final int MODE_CARRY = 2;

    public record DownedView(
            String uuid,
            String name,
            String dimension,
            double x,
            double y,
            double z,
            int bleedTicks,
            int maxBleedTicks,
            int reviveTicks,
            int maxReviveTicks,
            String reviverName,
            String draggerUuid,
            String draggerName,
            double dragX,
            double dragY,
            double dragZ,
            int holdMode,
            int throwSeq,
            double throwVx,
            double throwVy,
            double throwVz,
            boolean carrierMoving
    ) {}

    public enum CarryAnimState {
        NONE,
        CARRIER_IDLE,
        CARRIER_WALK,
        CARRIED_IDLE,
        CARRIED_WALK
    }

    private static volatile List<DownedView> DOWNED_LIST = List.of();
    private static volatile boolean wasSelfDowned = false;
    private static volatile boolean wasSelfCarried = false;
    private static volatile boolean wasHoldingTarget = false;
    private static volatile boolean lastGiveUpHeld = false;
    private static volatile int localGiveUpTicks = 0;
    private static volatile int lastThrowSeq = -1;
    private static volatile boolean dragLockActive = false;
    private static volatile float dragLockYaw = 0.0F;
    private static volatile float dragLockPitch = 0.0F;
    private static volatile boolean carryCamInit = false;
    private static final Set<Integer> FLIPPED_RENDER_IDS = ConcurrentHashMap.newKeySet();
    private static final Map<UUID, double[]> LAST_TICK_XZ = new ConcurrentHashMap<>();
    private static final Map<UUID, Long> LAST_MOVE_MS = new ConcurrentHashMap<>();
    private static final Map<UUID, Boolean> MOVING_CACHE = new ConcurrentHashMap<>();
    private static volatile Method cameraSetPosMethod;
    private static volatile boolean palBridgeLoaded = false;
    private static volatile double hudSmoothRatio = 1.0;
    private static volatile double hudSmoothGiveUp = 0.0;
    private static volatile boolean throwCharging = false;
    private static volatile int throwChargeTicks = 0;
    private static volatile double hudSmoothThrowCharge = 0.0;
    private static volatile long hudLastFrameNs = 0L;

    // The Nest Signature Palette (matching Nest Launcher & FancyMenu UI)
    private static final int NEST_BG = 0xE816110D;
    private static final int NEST_SURFACE = 0xF0211913;
    private static final int NEST_TRACK = 0xFF100C09;
    private static final int NEST_BORDER = 0xFF3B2D21;
    private static final int NEST_TEXT = 0xFFF5ECE0;
    private static final int NEST_MUTED = 0xFFA89682;
    private static final int NEST_GOLD = 0xFFE09F3E;
    private static final int NEST_GOLD_BRIGHT = 0xFFF6C667;
    private static final int NEST_SAGE = 0xFF6BC482;
    private static final int NEST_EMBER = 0xFFE06C60;

    private ReviveClient() {}

    public static void init() {
        SyncDownedPayload.setClientHandler(ReviveClient::onSync);
        try {
            if (net.neoforged.fml.ModList.get().isLoaded("player_animation_library")) {
                ReviveAnimBridge.init();
                palBridgeLoaded = true;
            }
        } catch (Throwable ignored) {}
        NeoForge.EVENT_BUS.addListener(ReviveClient::onRenderFramePre);
        NeoForge.EVENT_BUS.addListener(ReviveClient::onComputeCameraAngles);
        NeoForge.EVENT_BUS.addListener(ReviveClient::onComputeFov);
        NeoForge.EVENT_BUS.addListener(ReviveClient::onRenderPlayerPre);
        NeoForge.EVENT_BUS.addListener(ReviveClient::onRenderPlayerPost);
        NeoForge.EVENT_BUS.addListener(ReviveClient::onClientTickPre);
        NeoForge.EVENT_BUS.addListener(ReviveClient::onClientTick);
        NeoForge.EVENT_BUS.addListener(ReviveClient::onScreenOpening);
        NeoForge.EVENT_BUS.addListener(ReviveClient::onMovementInput);
        NeoForge.EVENT_BUS.addListener(ReviveClient::onRenderGui);
        NeoForge.EVENT_BUS.addListener(ReviveClient::onLogout);
    }

    private static void onLogout(ClientPlayerNetworkEvent.LoggingOut event) {
        DOWNED_LIST = List.of();
        wasSelfDowned = false;
        wasSelfCarried = false;
        lastGiveUpHeld = false;
        localGiveUpTicks = 0;
        throwCharging = false;
        throwChargeTicks = 0;
        hudSmoothThrowCharge = 0.0;
        lastThrowSeq = -1;
        dragLockActive = false;
        carryCamInit = false;
        FLIPPED_RENDER_IDS.clear();
        LAST_TICK_XZ.clear();
        LAST_MOVE_MS.clear();
        MOVING_CACHE.clear();
        if (palBridgeLoaded) {
            try {
                ReviveAnimBridge.clearAll();
            } catch (Throwable ignored) {}
        }
    }

    private static void samplePlayerMovementTick(Minecraft mc) {
        if (mc.level == null) return;
        long now = System.currentTimeMillis();
        for (Player p : mc.level.players()) {
            UUID id = p.getUUID();
            double x = p.getX();
            double z = p.getZ();
            double[] prev = LAST_TICK_XZ.put(id, new double[]{x, z});
            double step = (prev != null) ? Math.hypot(x - prev[0], z - prev[1]) : 0.0;
            double dx = p.getX() - p.xo;
            double dz = p.getZ() - p.zo;
            double dm = Math.hypot(p.getDeltaMovement().x, p.getDeltaMovement().z);
            boolean movingNow = step > 0.006 || Math.hypot(dx, dz) > 0.008 || dm > 0.012;
            if (movingNow) {
                LAST_MOVE_MS.put(id, now);
                MOVING_CACHE.put(id, Boolean.TRUE);
            } else {
                Long last = LAST_MOVE_MS.get(id);
                MOVING_CACHE.put(id, last != null && (now - last) < 180L);
            }
        }
    }

    private static boolean isPlayerMoving(Player p) {
        if (p == null) return false;
        Boolean cached = MOVING_CACHE.get(p.getUUID());
        if (cached != null) return cached;
        return Math.hypot(p.getX() - p.xo, p.getZ() - p.zo) > 0.008;
    }

    public static boolean isPlayerCarried(Player player) {
        CarryAnimState st = getCarryAnimState(player);
        return st == CarryAnimState.CARRIED_IDLE || st == CarryAnimState.CARRIED_WALK;
    }

    public static CarryAnimState getCarryAnimState(Player player) {
        if (player == null || DOWNED_LIST.isEmpty()) return CarryAnimState.NONE;
        String uid = player.getUUID().toString();
        Minecraft mc = Minecraft.getInstance();
        Player local = mc.player;
        for (DownedView v : DOWNED_LIST) {
            if (v.holdMode() != MODE_CARRY) continue;
            if (uid.equals(v.draggerUuid())) {
                boolean moving = (local != null && player == local) ? isPlayerMoving(player) : v.carrierMoving();
                return moving ? CarryAnimState.CARRIER_WALK : CarryAnimState.CARRIER_IDLE;
            }
            if (uid.equals(v.uuid())) {
                boolean moving;
                if (local != null && v.draggerUuid().equals(local.getUUID().toString())) {
                    moving = isPlayerMoving(local);
                } else {
                    moving = v.carrierMoving();
                }
                return moving ? CarryAnimState.CARRIED_WALK : CarryAnimState.CARRIED_IDLE;
            }
        }
        return CarryAnimState.NONE;
    }

    private static void onSync(String encoded) {
        List<DownedView> next = new ArrayList<>();
        if (encoded != null && !encoded.isBlank()) {
            for (String line : encoded.split("\n")) {
                String[] p = line.split("\\|", -1);
                if (p.length >= 21) {
                    next.add(new DownedView(
                            p[0],
                            p[1],
                            p[2],
                            parseDouble(p[3], 0.0),
                            parseDouble(p[4], 0.0),
                            parseDouble(p[5], 0.0),
                            parseInt(p[6], 0),
                            Math.max(1, parseInt(p[7], 2400)),
                            parseInt(p[8], 0),
                            Math.max(1, parseInt(p[9], 70)),
                            p[10],
                            p[11],
                            p[12],
                            parseDouble(p[13], 0.0),
                            parseDouble(p[14], 0.0),
                            parseDouble(p[15], 0.0),
                            parseInt(p[16], 0),
                            parseInt(p[17], 0),
                            parseDouble(p[18], 0.0),
                            parseDouble(p[19], 0.0),
                            parseDouble(p[20], 0.0),
                            p.length >= 22 && "1".equals(p[21].trim())
                    ));
                }
            }
        }
        DOWNED_LIST = next;
    }

    private static int parseInt(String s, int def) {
        try { return Integer.parseInt(s.trim()); } catch (Exception e) { return def; }
    }

    private static double parseDouble(String s, double def) {
        try { return Double.parseDouble(s.trim()); } catch (Exception e) { return def; }
    }

    private static DownedView findSelf(LocalPlayer me) {
        if (me == null) return null;
        String myId = me.getUUID().toString();
        for (DownedView v : DOWNED_LIST) {
            if (myId.equals(v.uuid())) return v;
        }
        return null;
    }

    private static DownedView findHeldTarget(LocalPlayer me) {
        if (me == null) return null;
        String myId = me.getUUID().toString();
        for (DownedView v : DOWNED_LIST) {
            if (myId.equals(v.draggerUuid()) && v.holdMode() != MODE_NONE) return v;
        }
        return null;
    }

    private static DownedView findNearestDowned(LocalPlayer me, double maxDist) {
        if (me == null) return null;
        String myDim = me.level().dimension().identifier().toString();
        String myId = me.getUUID().toString();
        double bestSq = maxDist * maxDist;
        DownedView best = null;
        for (DownedView v : DOWNED_LIST) {
            if (myId.equals(v.uuid()) || !myDim.equals(v.dimension())) continue;
            double dx = v.x() - me.getX();
            double dy = v.y() - me.getY();
            double dz = v.z() - me.getZ();
            double sq = dx * dx + dy * dy + dz * dz;
            if (sq <= bestSq) {
                bestSq = sq;
                best = v;
            }
        }
        return best;
    }

    private static void applyDragCameraLock(LocalPlayer me, DownedView held) {
        Minecraft mc = Minecraft.getInstance();
        if (me != null && held != null && held.holdMode() == MODE_DRAG) {
            double tx = held.x();
            double tz = held.z();
            if (mc.level != null) {
                for (Player rp : mc.level.players()) {
                    if (rp.getUUID().toString().equals(held.uuid())) {
                        tx = rp.getX();
                        tz = rp.getZ();
                        break;
                    }
                }
            }
            double dx = tx - me.getX();
            double dz = tz - me.getZ();
            if (dx * dx + dz * dz > 1e-4) {
                dragLockYaw = (float) (Math.toDegrees(Math.atan2(dz, dx)) - 90.0);
                dragLockActive = true;
            } else if (!dragLockActive) {
                dragLockYaw = me.getYRot();
                dragLockActive = true;
            }
            float diff = Mth.wrapDegrees(me.getYRot() - dragLockYaw);
            if (diff > 90.0F || diff < -90.0F) {
                float clampedYaw = dragLockYaw + Math.max(-90.0F, Math.min(90.0F, diff));
                me.setYRot(clampedYaw);
                me.yRotO = clampedYaw;
                me.yHeadRot = clampedYaw;
            }
        } else {
            dragLockActive = false;
        }
    }

    private static void applyCarryCameraLock(LocalPlayer me, Player carrier) {
        Minecraft mc = Minecraft.getInstance();
        if (me == null || carrier == null) {
            carryCamInit = false;
            return;
        }
        float backYaw = Mth.wrapDegrees(carrier.yBodyRot + 180.0F);
        if (!carryCamInit) {
            carryCamInit = true;
            float startYaw = Mth.wrapDegrees(backYaw - 22.0F);
            me.setYRot(startYaw);
            me.yRotO = startYaw;
            me.yHeadRot = startYaw;
            me.yHeadRotO = startYaw;
            me.setXRot(52.0F);
            me.xRotO = 52.0F;
            return;
        }
        // Only restrict shoulder/ground cone in First Person so F5 / V 3D camera can orbit freely
        if (!mc.options.getCameraType().isFirstPerson() || mc.gameRenderer.mainCamera().isDetached()) {
            return;
        }
        float yawDiff = Mth.wrapDegrees(me.getYRot() - backYaw);
        // Asymmetric cone: wide left look (-105 deg) away from carrier torso, tighter right look (+35 deg)
        if (yawDiff > 35.0F || yawDiff < -105.0F) {
            float clampedYaw = backYaw + Mth.clamp(yawDiff, -105.0F, 35.0F);
            me.setYRot(clampedYaw);
            me.yRotO = clampedYaw;
            me.yHeadRot = clampedYaw;
            me.yHeadRotO = clampedYaw;
        }
        float pitch = me.getXRot();
        if (pitch < 6.0F || pitch > 82.0F) {
            float clampedPitch = Mth.clamp(pitch, 6.0F, 82.0F);
            me.setXRot(clampedPitch);
            me.xRotO = clampedPitch;
        }
    }

    private static void onRenderFramePre(RenderFrameEvent.Pre event) {
        Minecraft mc = Minecraft.getInstance();
        LocalPlayer me = mc.player;
        if (me == null) return;
        DownedView self = findSelf(me);
        if (self == null) {
            carryCamInit = false;
            applyDragCameraLock(me, findHeldTarget(me));
        } else {
            dragLockActive = false;
            Player carrier = findActiveCarrier(me);
            if (carrier != null) {
                applyCarryCameraLock(me, carrier);
            } else {
                carryCamInit = false;
            }
        }
    }

    private static void setCameraPosSafe(Camera cam, double x, double y, double z) {
        try {
            Method m = cameraSetPosMethod;
            if (m == null) {
                try {
                    m = Camera.class.getMethod("setPosition", double.class, double.class, double.class);
                } catch (NoSuchMethodException ignored) {
                    m = Camera.class.getDeclaredMethod("setPosition", double.class, double.class, double.class);
                    m.setAccessible(true);
                }
                cameraSetPosMethod = m;
            }
            m.invoke(cam, x, y, z);
        } catch (Throwable ignored) {}
    }

    private static Player findActiveCarrier(LocalPlayer me) {
        Minecraft mc = Minecraft.getInstance();
        if (me == null || mc.level == null) return null;
        DownedView self = findSelf(me);
        if (self == null || self.holdMode() != MODE_CARRY || self.draggerUuid().isEmpty()) return null;
        for (Player p : mc.level.players()) {
            if (p.getUUID().toString().equals(self.draggerUuid())) {
                return p;
            }
        }
        return null;
    }

    private static void onComputeCameraAngles(ViewportEvent.ComputeCameraAngles event) {
        Minecraft mc = Minecraft.getInstance();
        LocalPlayer me = mc.player;
        if (me == null || event.getCamera().isDetached()) return;
        if (findActiveCarrier(me) != null) {
            event.setRoll(-8.0F);
        }
    }

    private static void onComputeFov(ViewportEvent.ComputeFov event) {
        Minecraft mc = Minecraft.getInstance();
        LocalPlayer me = mc.player;
        if (me == null) return;
        Player dragger = findActiveCarrier(me);
        if (dragger == null) return;

        Camera cam = event.getCamera();
        float pt = event.getPartialTick();
        Vec3 draggerPos = dragger.getPosition(pt);

        if (cam.isDetached()) {
            // Let F5 and Punchy 3D camera (V) run their native damped camera solver cleanly
            return;
        }

        double rad = Math.toRadians(Mth.lerp(pt, dragger.yBodyRotO, dragger.yBodyRot));
        double backX = Math.sin(rad);
        double backZ = -Math.cos(rad);
        double rightX = -Math.cos(rad);
        double rightZ = -Math.sin(rad);

        // Runs after Camera.alignWithEntity: rests victim first-person POV behind carrier's shoulder
        double px = draggerPos.x + backX * 0.48 + rightX * 0.34;
        double py = draggerPos.y + 1.48;
        double pz = draggerPos.z + backZ * 0.48 + rightZ * 0.34;
        setCameraPosSafe(cam, px, py, pz);
    }

    private static void onRenderPlayerPre(RenderPlayerEvent.Pre<?> event) {
        Minecraft mc = Minecraft.getInstance();
        if (mc.level == null || DOWNED_LIST.isEmpty()) return;
        int entityId = event.getRenderState().id;
        Entity ent = mc.level.getEntity(entityId);
        if (ent == null) return;
        String uid = ent.getUUID().toString();
        String myId = mc.player != null ? mc.player.getUUID().toString() : "";
        for (DownedView v : DOWNED_LIST) {
            if (v.holdMode() == MODE_CARRY && uid.equals(v.draggerUuid())) {
                event.getRenderState().isCrouching = false;
                return;
            }
            if (!uid.equals(v.uuid())) continue;
            if (v.holdMode() == MODE_CARRY && !myId.isEmpty() && myId.equals(v.draggerUuid()) && !myId.equals(uid)
                    && mc.options.getCameraType().isFirstPerson()) {
                // Hide carried player's model in carrier's own first-person view so hands/feet never block vision
                event.setCanceled(true);
                return;
            }
            if (v.holdMode() == MODE_DRAG) {
                PoseStack ps = event.getPoseStack();
                ps.pushPose();
                double rad = Math.toRadians(event.getRenderState().bodyRot);
                Vector3f spineAxis = new Vector3f((float) (-Math.sin(rad)), 0.0F, (float) Math.cos(rad));
                if (spineAxis.lengthSquared() < 1e-4F) {
                    spineAxis.set(0.0F, 0.0F, 1.0F);
                } else {
                    spineAxis.normalize();
                }
                ps.translate(0.0F, 0.28F, 0.0F);
                ps.rotateDegrees(Axis.of(spineAxis), 180.0F);
                ps.translate(0.0F, -0.28F, 0.0F);
                FLIPPED_RENDER_IDS.add(entityId);
                return;
            } else if (v.holdMode() == MODE_CARRY) {
                event.getRenderState().swimAmount = 0.0F;
                event.getRenderState().isVisuallySwimming = false;
                event.getRenderState().isCrouching = false;
                event.getRenderState().pose = Pose.STANDING;
                for (Player p : mc.level.players()) {
                    if (v.draggerUuid().equals(p.getUUID().toString())) {
                        float pt = mc.getDeltaTracker().getGameTimeDeltaPartialTick(true);
                        event.getRenderState().bodyRot = Mth.lerp(pt, p.yBodyRotO, p.yBodyRot);
                        event.getRenderState().yRot = 0.0F;
                        event.getRenderState().xRot = 0.0F;
                        break;
                    }
                }
                return;
            }
        }
    }

    private static void onRenderPlayerPost(RenderPlayerEvent.Post<?> event) {
        if (FLIPPED_RENDER_IDS.remove(event.getRenderState().id)) {
            event.getPoseStack().popPose();
        }
    }

    private static void onScreenOpening(ScreenEvent.Opening event) {
        Minecraft mc = Minecraft.getInstance();
        if (mc.player != null && findSelf(mc.player) != null) {
            Screen next = event.getNewScreen();
            if (next instanceof AbstractContainerScreen<?>) {
                event.setCanceled(true);
            }
        }
    }

    private static void anchorCarriedPlayers(Minecraft mc, LocalPlayer me) {
        if (mc.level == null || DOWNED_LIST.isEmpty()) return;
        String myId = me.getUUID().toString();
        for (DownedView v : DOWNED_LIST) {
            if (v.holdMode() != MODE_CARRY) continue;
            if (myId.equals(v.uuid())) {
                double px = v.dragX();
                double py = v.dragY();
                double pz = v.dragZ();
                for (Player p : mc.level.players()) {
                    if (p.getUUID().toString().equals(v.draggerUuid())) {
                        me.xo = p.xo;
                        me.yo = p.yo;
                        me.zo = p.zo;
                        px = p.getX();
                        py = p.getY();
                        pz = p.getZ();
                        me.yBodyRotO = p.yBodyRotO;
                        me.yBodyRot = p.yBodyRot;
                        break;
                    }
                }
                me.setPos(px, py, pz);
                me.setDeltaMovement(0.0, 0.0, 0.0);
                me.resetFallDistance();
                continue;
            }
            Player targetRp = null;
            Player draggerRp = null;
            for (Player p : mc.level.players()) {
                String pid = p.getUUID().toString();
                if (pid.equals(v.uuid())) targetRp = p;
                else if (pid.equals(v.draggerUuid())) draggerRp = p;
            }
            if (targetRp != null) {
                if (draggerRp != null) {
                    targetRp.xo = draggerRp.xo;
                    targetRp.yo = draggerRp.yo;
                    targetRp.zo = draggerRp.zo;
                    targetRp.setPos(draggerRp.getX(), draggerRp.getY(), draggerRp.getZ());
                    targetRp.yBodyRotO = draggerRp.yBodyRotO;
                    targetRp.yBodyRot = draggerRp.yBodyRot;
                } else {
                    targetRp.setPos(v.dragX(), v.dragY(), v.dragZ());
                }
                targetRp.setDeltaMovement(0.0, 0.0, 0.0);
                targetRp.resetFallDistance();
            }
        }
    }

    private static void onClientTickPre(ClientTickEvent.Pre event) {
        Minecraft mc = Minecraft.getInstance();
        LocalPlayer me = mc.player;
        if (me == null || mc.getConnection() == null) return;

        anchorCarriedPlayers(mc, me);

        DownedView self = findSelf(me);
        if (self != null) {
            dragLockActive = false;
            // Block opening inventory key & close any open container while downed
            while (mc.options.keyInventory.consumeClick()) {}
            if (mc.gui.screen() instanceof AbstractContainerScreen<?>) {
                me.closeContainer();
                mc.gui.setScreen(null);
            }

            if (self.throwSeq() > 0 && self.throwSeq() != lastThrowSeq) {
                lastThrowSeq = self.throwSeq();
                wasSelfCarried = false;
                me.noPhysics = false;
                me.setNoGravity(false);
                me.setPos(self.dragX(), self.dragY(), self.dragZ());
                me.setDeltaMovement(self.throwVx(), self.throwVy(), self.throwVz());
                me.resetFallDistance();
                return;
            }
            if (lastThrowSeq == -1) {
                lastThrowSeq = self.throwSeq();
            }

            if (self.holdMode() == MODE_CARRY) {
                wasSelfCarried = true;
                me.setNoGravity(true);
                me.noPhysics = true;
            } else {
                if (wasSelfCarried) {
                    wasSelfCarried = false;
                    me.noPhysics = false;
                    me.setNoGravity(false);
                }
                // Ground drag glide: flat XZ pull only (cannot go up blocks!)
                if (self.holdMode() == MODE_DRAG && !self.draggerUuid().isEmpty()) {
                    double dx = self.dragX() - me.getX();
                    double dz = self.dragZ() - me.getZ();
                    double hDist = Math.hypot(dx, dz);
                    if (hDist > 0.08) {
                        double speed = Math.min(0.40, hDist * 0.50);
                        double vx = (dx / hDist) * speed;
                        double vz = (dz / hDist) * speed;
                        me.setDeltaMovement(vx, Math.min(0.0, me.getDeltaMovement().y), vz);
                        me.resetFallDistance();
                    }
                }
            }
            return;
        }

        if (wasSelfCarried) {
            wasSelfCarried = false;
            me.noPhysics = false;
            me.setNoGravity(false);
        }

        DownedView held = findHeldTarget(me);
        applyDragCameraLock(me, held);

        boolean dragPressed = false;
        boolean carryPressed = false;
        boolean throwPressed = false;
        float throwPower = 0.0F;
        boolean activeWindow = mc.isWindowActive() && mc.gui.screen() == null;

        if (activeWindow && held != null && held.holdMode() == MODE_DRAG) {
            while (mc.options.keyJump.consumeClick()) {}
        }
        if (held != null && held.holdMode() == MODE_CARRY) {
            while (mc.options.keyJump.consumeClick()) {}
            boolean spaceDown = activeWindow && mc.options.keyJump.isDown();
            if (spaceDown) {
                throwCharging = true;
                throwChargeTicks = Math.min(24, throwChargeTicks + 1);
            } else if (throwCharging) {
                throwPressed = true;
                // First tap / <= 2 ticks counts as 0% (clean drop in front), charging up to 24 ticks reaches 100%
                throwPower = (throwChargeTicks <= 2) ? 0.0F : Math.min(1.0F, (throwChargeTicks - 2) / 22.0F);
                throwCharging = false;
                throwChargeTicks = 0;
            }
        } else {
            throwCharging = false;
            throwChargeTicks = 0;
        }
        DownedView nearby = (held != null) ? held : findNearestDowned(me, 4.0);
        if (activeWindow && nearby != null) {
            if (mc.options.keySwapOffhand.consumeClick()) {
                while (mc.options.keySwapOffhand.consumeClick()) {}
                if (mc.options.keyShift.isDown()) {
                    carryPressed = true;
                } else {
                    dragPressed = true;
                }
            }
        }

        if (dragPressed || carryPressed || throwPressed) {
            try {
                ClientPacketDistributor.sendToServer(new ReviveHoldPayload(dragPressed, carryPressed, throwPressed, throwPower, false));
            } catch (Throwable ignored) {}
        }
    }

    private static void onClientTick(ClientTickEvent.Post event) {
        Minecraft mc = Minecraft.getInstance();
        LocalPlayer me = mc.player;
        if (me == null || mc.getConnection() == null) return;
        anchorCarriedPlayers(mc, me);
        samplePlayerMovementTick(mc);

        DownedView self = findSelf(me);
        if (self != null) {
            wasSelfDowned = true;
            me.setForcedPose(self.holdMode() == MODE_CARRY ? Pose.STANDING : Pose.SWIMMING);
            me.setSprinting(false);
            while (mc.options.keyInventory.consumeClick()) {}
            if (mc.gui.screen() instanceof AbstractContainerScreen<?>) {
                me.closeContainer();
                mc.gui.setScreen(null);
            }
        } else if (wasSelfDowned) {
            wasSelfDowned = false;
            wasSelfCarried = false;
            lastThrowSeq = -1;
            me.noPhysics = false;
            me.setNoGravity(false);
            me.setForcedPose(null);
        } else {
            DownedView held = findHeldTarget(me);
            if (held != null) {
                if (held.holdMode() == MODE_DRAG) {
                    wasHoldingTarget = true;
                    me.setForcedPose(Pose.CROUCHING);
                } else if (wasHoldingTarget) {
                    wasHoldingTarget = false;
                    me.setForcedPose(null);
                }
                me.setSprinting(false);
            } else if (wasHoldingTarget) {
                wasHoldingTarget = false;
                me.setForcedPose(null);
            }
            applyDragCameraLock(me, held);
        }

        if (palBridgeLoaded) {
            try {
                ReviveAnimBridge.syncTick();
            } catch (Throwable ignored) {}
        }
        ReviveExpressionsBridge.ensureHooked();

        boolean giveUpDown = (self != null && mc.isWindowActive() && mc.gui.screen() == null && mc.options.keyJump.isDown());

        if (giveUpDown) {
            localGiveUpTicks = Math.min(30, localGiveUpTicks + 1);
        } else {
            localGiveUpTicks = 0;
        }

        if (giveUpDown != lastGiveUpHeld) {
            lastGiveUpHeld = giveUpDown;
            try {
                ClientPacketDistributor.sendToServer(new ReviveHoldPayload(false, false, false, 0.0F, giveUpDown));
            } catch (Throwable ignored) {}
        }
    }

    private static void onMovementInput(MovementInputUpdateEvent event) {
        if (!(event.getEntity() instanceof LocalPlayer me)) return;
        DownedView self = findSelf(me);
        if (self != null) {
            ClientInput ci = event.getInput();
            Input k = ci.keyPresses;
            boolean held = self.holdMode() != MODE_NONE;
            ci.keyPresses = held
                    ? new Input(false, false, false, false, false, false, false)
                    : new Input(k.forward(), k.backward(), k.left(), k.right(), false, false, false);
            me.setSprinting(false);
            return;
        }
        DownedView held = findHeldTarget(me);
        if (held != null) {
            if (held.holdMode() == MODE_DRAG) {
                // Dragger is forced into crouch while pulling on the ground
                ClientInput ci = event.getInput();
                Input k = ci.keyPresses;
                ci.keyPresses = new Input(k.forward(), k.backward(), k.left(), k.right(), false, true, false);
                me.setSprinting(false);
            } else if (held.holdMode() == MODE_CARRY) {
                // Suppress jump while carrying so holding [Space] charges the throw smoothly
                ClientInput ci = event.getInput();
                Input k = ci.keyPresses;
                ci.keyPresses = new Input(k.forward(), k.backward(), k.left(), k.right(), false, false, false);
                me.setSprinting(false);
            }
        }
    }

    private static int withAlpha(int argb, double alphaMul) {
        int baseA = (argb >>> 24) & 0xFF;
        int a = Math.max(0, Math.min(255, (int) Math.round(baseA * alphaMul)));
        return (a << 24) | (argb & 0x00FFFFFF);
    }

    private static void fillSmoothRoundedRect(GuiGraphicsExtractor g, float x, float y, float w, float h, float radius, int color) {
        if (w <= 0.0F || h <= 0.0F) return;
        float r = Math.min(radius, Math.min(w, h) * 0.5F);
        int ix = Math.round(x * 2.0F);
        int iy = Math.round(y * 2.0F);
        int iw = Math.round(w * 2.0F);
        int ih = Math.round(h * 2.0F);
        float sr = r * 2.0F;
        int cr = (int) Math.ceil(sr);

        g.pose().pushMatrix();
        g.pose().scale(0.5F, 0.5F);

        if (ih > cr * 2) {
            g.fill(ix, iy + cr, ix + iw, iy + ih - cr, color);
        }
        int capRows = Math.min(cr, (ih + 1) / 2);
        for (int row = 0; row < capRows; row++) {
            double dy = sr - (row + 0.5);
            double dx = Math.sqrt(Math.max(0.0, sr * sr - dy * dy));
            double inset = Math.max(0.0, sr - dx);
            int fullInset = (int) Math.floor(inset);
            double edgeCov = Math.max(0.0, Math.min(1.0, 1.0 - (inset - fullInset)));

            int topY = iy + row;
            int botY = iy + ih - 1 - row;
            int leftX = ix + fullInset + 1;
            int rightX = ix + iw - fullInset - 1;
            if (rightX > leftX) {
                g.fill(leftX, topY, rightX, topY + 1, color);
                if (botY > topY) {
                    g.fill(leftX, botY, rightX, botY + 1, color);
                }
            }
            if (edgeCov > 0.05) {
                int edgeCol = withAlpha(color, edgeCov);
                int lx = ix + fullInset;
                int rx = ix + iw - 1 - fullInset;
                g.fill(lx, topY, lx + 1, topY + 1, edgeCol);
                if (rx > lx) g.fill(rx, topY, rx + 1, topY + 1, edgeCol);
                if (botY > topY) {
                    g.fill(lx, botY, lx + 1, botY + 1, edgeCol);
                    if (rx > lx) g.fill(rx, botY, rx + 1, botY + 1, edgeCol);
                }
            }
        }
        g.pose().popMatrix();
    }

    private static void drawSmoothRoundedCard(GuiGraphicsExtractor g, float x, float y, float w, float h, float radius, int accentCol) {
        // Soft multi-step drop shadow
        fillSmoothRoundedRect(g, x - 2.0F, y - 1.0F, w + 4.0F, h + 4.5F, radius + 2.0F, 0x26080503);
        fillSmoothRoundedRect(g, x - 0.5F, y + 0.5F, w + 1.0F, h + 2.0F, radius + 0.8F, 0x48080503);
        // Main espresso card + warm surface inner tint + bronze frame + subtle accent top shimmer
        fillSmoothRoundedRect(g, x, y, w, h, radius, NEST_BORDER);
        fillSmoothRoundedRect(g, x + 0.8F, y + 0.8F, w - 1.6F, h - 1.6F, Math.max(1.5F, radius - 0.8F), NEST_BG);
        fillSmoothRoundedRect(g, x + 1.2F, y + 1.2F, w - 2.4F, h * 0.48F, Math.max(1.2F, radius - 1.2F), 0x222C2219);
        // Signature Nest top hairline rim
        fillSmoothRoundedRect(g, x + radius, y + 0.7F, Math.max(4.0F, w - radius * 2.0F), 1.1F, 0.5F, withAlpha(accentCol, 0.75));
    }

    private static void drawScaledText(GuiGraphicsExtractor g, Font font, String text, float x, float y, float scale, int color, boolean shadow) {
        g.pose().pushMatrix();
        g.pose().translate(x, y);
        g.pose().scale(scale, scale);
        g.text(font, text, 0, 0, color, shadow);
        g.pose().popMatrix();
    }

    private static void onRenderGui(RenderGuiEvent.Post event) {
        List<DownedView> list = DOWNED_LIST;
        if (list.isEmpty()) {
            hudSmoothRatio = 1.0;
            hudSmoothGiveUp = 0.0;
            hudLastFrameNs = 0L;
            return;
        }

        long nowNs = System.nanoTime();
        double dt = (hudLastFrameNs == 0L) ? 0.016 : Math.min(0.1, (nowNs - hudLastFrameNs) / 1.0e9);
        hudLastFrameNs = nowNs;
        double smoothAlpha = 1.0 - Math.exp(-14.0 * dt);

        Minecraft mc = Minecraft.getInstance();
        LocalPlayer me = mc.player;
        if (me == null) return;

        GuiGraphicsExtractor g = event.getGuiGraphics();
        int sw = mc.getWindow().getGuiScaledWidth();
        int sh = mc.getWindow().getGuiScaledHeight();
        DownedView self = findSelf(me);
        float pulse = 0.5F + 0.5F * (float) Math.sin(nowNs / 1.8e8);

        if (self != null) {
            boolean reviving = self.reviveTicks() > 0 && !self.reviverName().isEmpty();
            boolean carried = !reviving && self.holdMode() == MODE_CARRY && !self.draggerUuid().isEmpty();
            boolean dragged = !reviving && !carried && self.holdMode() == MODE_DRAG && !self.draggerUuid().isEmpty();
            boolean urgent = !reviving && self.bleedTicks() <= 200;

            double bleedRatio = Math.max(0.0, Math.min(1.0, self.bleedTicks() / (double) self.maxBleedTicks()));
            double targetRatio = reviving
                    ? Math.min(1.0, self.reviveTicks() / (double) self.maxReviveTicks())
                    : bleedRatio;
            hudSmoothRatio += (targetRatio - hudSmoothRatio) * smoothAlpha;
            double targetGiveUp = Math.max(0.0, Math.min(1.0, localGiveUpTicks / 30.0));
            hudSmoothGiveUp += (targetGiveUp - hudSmoothGiveUp) * smoothAlpha;

            // Gentle vision blur (radius 1 normally, 2 when low time, 0 when reviving) so world remains readable
            if (mc.gui.screen() == null) {
                try {
                    int blurRadius = reviving ? 0 : (bleedRatio <= 0.35 ? 2 : 1);
                    if (blurRadius > 0) {
                        mc.gameRenderer.gameRenderState().optionsRenderState.menuBackgroundBlurriness = blurRadius;
                        g.nextStratum();
                        g.blurBeforeThisStratum();
                    }
                } catch (Throwable ignored) {}
            }

            // Progressive vision darkening & smooth GPU-interpolated edge vignette (zero boxy corner steps)
            double darkStrength = reviving ? 0.20 : (0.30 + 0.42 * (1.0 - bleedRatio));
            int scrimCol = withAlpha(0xFF0E0A07, darkStrength);
            g.fill(0, 0, sw, sh, scrimCol);

            int ringTint = reviving ? NEST_SAGE : (urgent ? NEST_EMBER : 0xFF080503);
            double edgeAlpha = reviving ? 0.24 : (urgent ? (0.48 + 0.18 * pulse) : (0.44 + 0.20 * (1.0 - bleedRatio)));
            int edgeCol = withAlpha(ringTint, edgeAlpha);
            int clearCol = ringTint & 0x00FFFFFF;
            int edgeY = Math.max(24, (int) Math.round(sh * 0.36));
            int edgeX = Math.max(24, (int) Math.round(sw * 0.26));
            g.fillGradient(0, 0, sw, edgeY, edgeCol, clearCol);
            g.fillGradient(0, sh - edgeY, sw, sh, clearCol, edgeCol);
            g.pose().pushMatrix();
            g.pose().translate(0.0F, (float) sh);
            g.pose().rotate((float) (-Math.PI / 2.0));
            g.fillGradient(0, 0, sh, edgeX, edgeCol, clearCol);
            g.pose().popMatrix();
            g.pose().pushMatrix();
            g.pose().translate((float) sw, 0.0F);
            g.pose().rotate((float) (Math.PI / 2.0));
            g.fillGradient(0, 0, sh, edgeX, edgeCol, clearCol);
            g.pose().popMatrix();

            int accent = reviving ? NEST_SAGE : (urgent ? withAlpha(NEST_EMBER, 0.78 + 0.22 * pulse) : NEST_GOLD);
            int barColor = reviving ? NEST_SAGE : (urgent ? NEST_EMBER : NEST_GOLD);

            // Centered status text & time until death
            float cy = sh * 0.5F - 24.0F;
            String titleTxt = reviving
                    ? ("BEING REVIVED BY " + self.reviverName().toUpperCase(Locale.ROOT))
                    : carried
                    ? ("WOUNDED  ·  CARRIED BY " + self.draggerName().toUpperCase(Locale.ROOT))
                    : dragged
                    ? ("WOUNDED  ·  DRAGGED BY " + self.draggerName().toUpperCase(Locale.ROOT))
                    : "YOU ARE WOUNDED";
            float titleW = mc.font.width(titleTxt) * 1.15F;
            drawScaledText(g, mc.font, titleTxt, (sw - titleW) * 0.5F, cy - 16.0F, 1.15F, accent, true);

            String timeTxt = reviving
                    ? ("Stabilizing... " + Math.min(100, (self.reviveTicks() * 100) / self.maxReviveTicks()) + "%")
                    : (formatCountdown(self.bleedTicks()) + " until death");
            int timeCol = reviving ? NEST_SAGE : (urgent ? 0xFFFF7A70 : NEST_GOLD_BRIGHT);
            float timeW = mc.font.width(timeTxt) * 1.38F;
            drawScaledText(g, mc.font, timeTxt, (sw - timeW) * 0.5F, cy + 2.0F, 1.38F, timeCol, true);

            float barW = 190.0F;
            float barX = (sw - barW) * 0.5F;
            float barY = cy + 21.0F;
            fillSmoothRoundedRect(g, barX, barY, barW, 4.5F, 2.25F, 0xCC120D0A);
            float fillW = (float) (barW * Math.max(0.0, Math.min(1.0, hudSmoothRatio)));
            if (fillW > 2.2F) {
                fillSmoothRoundedRect(g, barX, barY, fillW, 4.5F, 2.25F, barColor);
                fillSmoothRoundedRect(g, barX + 1.0F, barY + 0.6F, Math.max(1.0F, fillW - 2.0F), 1.2F, 0.6F, 0x45FFF6E6);
            }

            String warnTxt = "Your loot will be lost and left inside your corpse";
            float warnW = mc.font.width(warnTxt) * 0.86F;
            drawScaledText(g, mc.font, warnTxt, (sw - warnW) * 0.5F, cy + 31.0F, 0.86F, 0xFFE8D8C6, true);

            if (localGiveUpTicks > 0 || hudSmoothGiveUp > 0.02) {
                int gp = Math.min(100, (localGiveUpTicks * 100) / 30);
                String gTxt = "Giving up... " + gp + "%";
                float gw = mc.font.width(gTxt) * 0.84F;
                drawScaledText(g, mc.font, gTxt, (sw - gw) * 0.5F, cy + 47.0F, 0.84F, NEST_GOLD_BRIGHT, true);
                float gbW = 128.0F;
                float gbX = (sw - gbW) * 0.5F;
                fillSmoothRoundedRect(g, gbX, cy + 59.0F, gbW, 2.8F, 1.4F, 0xAA120D0A);
                float gFill = (float) (gbW * Math.max(0.0, Math.min(1.0, hudSmoothGiveUp)));
                if (gFill > 2.0F) {
                    fillSmoothRoundedRect(g, gbX, cy + 59.0F, gFill, 2.8F, 1.4F, NEST_GOLD);
                }
            } else {
                String gTxt = "Hold [SPACE] to Give Up";
                float gw = mc.font.width(gTxt) * 0.80F;
                drawScaledText(g, mc.font, gTxt, (sw - gw) * 0.5F, cy + 48.0F, 0.80F, NEST_MUTED, true);
            }
            return;
        }

        // Healthy player HUD: active revive, carrying/dragging bar, or nearby downed action prompt
        String myName = me.getGameProfile().name();
        DownedView activeTarget = null;
        DownedView heldTarget = findHeldTarget(me);
        for (DownedView v : list) {
            if (myName.equalsIgnoreCase(v.reviverName())) {
                activeTarget = v;
                break;
            }
        }
        if (activeTarget != null) {
            int bw = 208;
            int bh = 36;
            int bx = (sw - bw) / 2;
            int by = sh - 92;
            int pct = Math.min(100, (activeTarget.reviveTicks() * 100) / activeTarget.maxReviveTicks());
            double targetRatio = Math.min(1.0, activeTarget.reviveTicks() / (double) activeTarget.maxReviveTicks());
            hudSmoothRatio += (targetRatio - hudSmoothRatio) * smoothAlpha;

            drawSmoothRoundedCard(g, bx, by, bw, bh, 5.5F, NEST_SAGE);
            float tagW = mc.font.width("REVIVING") * 0.76F + 9.0F;
            fillSmoothRoundedRect(g, bx + 9.0F, by + 6.5F, tagW, 11.0F, 3.2F, withAlpha(NEST_SAGE, 0.22));
            drawScaledText(g, mc.font, "REVIVING", bx + 13.5F, by + 8.8F, 0.76F, NEST_SAGE, true);
            String pTxt = pct + "%";
            int statW = mc.font.width(pTxt);
            String nClip = mc.font.plainSubstrByWidth(activeTarget.name(), (int) (bw - tagW - statW - 28));
            drawScaledText(g, mc.font, nClip, bx + 13.0F + tagW, by + 8.2F, 0.88F, NEST_TEXT, true);
            drawScaledText(g, mc.font, pTxt, bx + bw - 10.0F - statW * 0.90F, by + 8.2F, 0.90F, NEST_SAGE, true);

            float barW = bw - 20.0F;
            fillSmoothRoundedRect(g, bx + 10.0F, by + 23.0F, barW, 5.0F, 2.5F, NEST_TRACK);
            float fillW = (float) (barW * Math.max(0.0, Math.min(1.0, hudSmoothRatio)));
            if (fillW > 2.5F) {
                fillSmoothRoundedRect(g, bx + 10.0F, by + 23.0F, fillW, 5.0F, 2.5F, NEST_SAGE);
                fillSmoothRoundedRect(g, bx + 11.0F, by + 23.6F, Math.max(1.0F, fillW - 2.0F), 1.3F, 0.65F, 0x45FFF6E6);
            }
        } else if (heldTarget != null) {
            boolean isCarry = heldTarget.holdMode() == MODE_CARRY;
            int bw = 244;
            int bh = 40;
            int bx = (sw - bw) / 2;
            int by = sh - 96;
            int badgeCol = isCarry ? NEST_GOLD : NEST_MUTED;
            String tag = isCarry ? "CARRYING" : "DRAGGING";

            drawSmoothRoundedCard(g, bx, by, bw, bh, 6.0F, NEST_GOLD);
            float tagW = mc.font.width(tag) * 0.76F + 9.0F;
            fillSmoothRoundedRect(g, bx + 9.0F, by + 6.5F, tagW, 11.0F, 3.2F, withAlpha(badgeCol, 0.22));
            drawScaledText(g, mc.font, tag, bx + 13.5F, by + 8.8F, 0.76F, NEST_GOLD_BRIGHT, true);

            String sTxt = formatCountdown(heldTarget.bleedTicks());
            int statW = mc.font.width(sTxt);
            String nClip = mc.font.plainSubstrByWidth(heldTarget.name(), (int) (bw - tagW - statW - 28));
            drawScaledText(g, mc.font, nClip, bx + 13.0F + tagW, by + 8.2F, 0.90F, NEST_TEXT, true);
            int sCol = heldTarget.bleedTicks() <= 200 ? NEST_EMBER : NEST_GOLD;
            drawScaledText(g, mc.font, sTxt, bx + bw - 10.0F - statW * 0.90F, by + 8.2F, 0.90F, sCol, true);

            double bleedRatio = Math.max(0.0, Math.min(1.0, heldTarget.bleedTicks() / (double) heldTarget.maxBleedTicks()));
            hudSmoothRatio += (bleedRatio - hudSmoothRatio) * smoothAlpha;
            double chargeTarget = (isCarry && throwCharging)
                    ? (throwChargeTicks <= 2 ? 0.0 : Math.min(1.0, (throwChargeTicks - 2) / 22.0))
                    : 0.0;
            hudSmoothThrowCharge += (chargeTarget - hudSmoothThrowCharge) * smoothAlpha;

            float barW = bw - 20.0F;
            fillSmoothRoundedRect(g, bx + 10.0F, by + 20.5F, barW, 3.2F, 1.6F, NEST_TRACK);
            if (isCarry && (throwCharging || hudSmoothThrowCharge > 0.02)) {
                float cFillW = (float) (barW * Math.max(0.0, Math.min(1.0, hudSmoothThrowCharge)));
                int cCol = chargeTarget >= 0.75 ? NEST_EMBER : NEST_GOLD_BRIGHT;
                if (cFillW > 2.0F) {
                    fillSmoothRoundedRect(g, bx + 10.0F, by + 20.5F, cFillW, 3.2F, 1.6F, cCol);
                }
                int cp = (int) Math.round(chargeTarget * 100.0);
                String cTxt = (cp == 0) ? "RELEASE TO DROP (0%)" : ("THROW CHARGE · " + cp + "%");
                float cw = mc.font.width(cTxt) * 0.80F;
                drawScaledText(g, mc.font, cTxt, bx + (bw - cw) * 0.5F, by + 27.5F, 0.80F, cCol, true);
            } else {
                float fillW = (float) (barW * Math.max(0.0, Math.min(1.0, hudSmoothRatio)));
                if (fillW > 2.0F) {
                    fillSmoothRoundedRect(g, bx + 10.0F, by + 20.5F, fillW, 3.2F, 1.6F, heldTarget.bleedTicks() <= 200 ? NEST_EMBER : NEST_GOLD);
                }
                String hint = isCarry ? "[Hold Space] Throw (0-100%)  ·  [Shift+F] Drop" : "[F] Release  ·  [Shift+F] Carry on Back";
                float hw = mc.font.width(hint) * 0.76F;
                drawScaledText(g, mc.font, hint, bx + (bw - hw) * 0.5F, by + 27.5F, 0.76F, NEST_MUTED, false);
            }
        } else {
            DownedView near = findNearestDowned(me, 3.6);
            if (near != null) {
                String prompt = "[Shift] Revive  ·  [F] Drag  ·  [Shift+F] Carry";
                float pw = mc.font.width(prompt) * 0.85F + 22.0F;
                float bh = 19.0F;
                float bx = (sw - pw) * 0.5F;
                float by = sh - 84.0F;
                drawSmoothRoundedCard(g, bx, by, pw, bh, 8.5F, NEST_GOLD);
                drawScaledText(g, mc.font, prompt, bx + 11.0F, by + 6.0F, 0.85F, NEST_TEXT, true);
            }
        }

        if (self == null) {
            float partialTick = event.getPartialTick().getGameTimeDeltaPartialTick(true);
            renderFloatingTimerCircles(mc, me, g, sw, sh, list, partialTick);
        }

        String myDim = me.level().dimension().identifier().toString();
        float ay = 10.0F;
        for (DownedView v : list) {
            if (!myDim.equals(v.dimension())) continue;
            double dx = v.x() - me.getX();
            double dy = v.y() - me.getY();
            double dz = v.z() - me.getZ();
            int dist = (int) Math.round(Math.sqrt(dx * dx + dy * dy + dz * dz));
            String secs = formatCountdown(v.bleedTicks());
            boolean isHeld = v.holdMode() != MODE_NONE;
            int dotCol = (v.reviveTicks() > 0 && !v.reviverName().isEmpty()) ? NEST_SAGE : (isHeld ? NEST_GOLD : NEST_EMBER);
            String alert = v.name() + " DOWN · " + dist + "m · " + secs;
            float aw = mc.font.width(alert) * 0.84F + 22.0F;
            float ax = sw - aw - 8.0F;
            drawSmoothRoundedCard(g, ax, ay, aw, 17.5F, 5.5F, dotCol);
            fillSmoothRoundedRect(g, ax + 6.5F, ay + 6.2F, 5.0F, 5.0F, 2.5F, withAlpha(dotCol, 0.72 + 0.28 * pulse));
            drawScaledText(g, mc.font, alert, ax + 15.0F, ay + 5.2F, 0.84F, NEST_TEXT, true);
            ay += 20.5F;
        }
    }

    private static String formatCountdown(int ticks) {
        int sec = Math.max(0, (int) Math.ceil(ticks / 20.0));
        if (sec >= 60) {
            return (sec / 60) + ":" + String.format(Locale.ROOT, "%02d", sec % 60);
        }
        return sec + "s";
    }

    private static void renderFloatingTimerCircles(
            Minecraft mc, LocalPlayer me, GuiGraphicsExtractor g, int sw, int sh, List<DownedView> list, float partialTick
    ) {
        if (mc.level == null) return;
        Camera cam = mc.gameRenderer.mainCamera();
        Vec3 camPos = cam.position();
        Vec3 camFwd = new Vec3(cam.forwardVector());
        String myId = me.getUUID().toString();
        String myDim = me.level().dimension().identifier().toString();
        Font font = mc.font;

        for (DownedView v : list) {
            if (myId.equals(v.uuid()) || !myDim.equals(v.dimension())) continue;

            Player rp = null;
            for (Player p : mc.level.players()) {
                if (p.getUUID().toString().equals(v.uuid())) {
                    rp = p;
                    break;
                }
            }
            Vec3 basePos = (rp != null) ? rp.getPosition(partialTick) : new Vec3(v.x(), v.y(), v.z());
            Vec3 anchor = basePos.add(0.0, 0.85, 0.0);

            Vec3 diff = anchor.subtract(camPos);
            double dist = diff.length();
            if (dist < 1.1 || dist > 64.0) continue;
            if (diff.dot(camFwd) <= 0.2) continue;

            Vec3 ndc = mc.gameRenderer.projectPointToScreen(anchor);
            if (ndc.z >= 1.0) continue;

            int cx = (int) Math.round((ndc.x * 0.5 + 0.5) * sw);
            int cy = (int) Math.round((-ndc.y * 0.5 + 0.5) * sh);
            if (cx < -24 || cx > sw + 24 || cy < -24 || cy > sh + 24) continue;

            boolean reviving = v.reviveTicks() > 0 && !v.reviverName().isEmpty();
            boolean held = !reviving && v.holdMode() != MODE_NONE;
            double ratio = reviving
                    ? (v.reviveTicks() / (double) v.maxReviveTicks())
                    : (v.bleedTicks() / (double) v.maxBleedTicks());
            ratio = Math.max(0.0, Math.min(1.0, ratio));

            float distScale = (float) Math.max(0.45, Math.min(1.0, 8.5 / Math.max(5.0, dist)));
            int accentCol = reviving ? NEST_SAGE : (held ? NEST_GOLD : (v.bleedTicks() <= 400 ? NEST_EMBER : NEST_GOLD));
            int pct = (int) Math.round(ratio * 100.0);
            String pctTxt = pct + "%";
            String timeTxt = formatCountdown(v.bleedTicks());

            g.pose().pushMatrix();
            g.pose().translate((float) cx, (float) cy);
            g.pose().scale(distScale, distScale);

            // 2x oversampled smooth anti-aliased frosted Nest medallion + progress ring
            g.pose().pushMatrix();
            g.pose().scale(0.5F, 0.5F);
            double innerR = 19.0;
            double outerR = 24.5;
            double haloR = 27.0;
            int rLim = 27;
            for (int dy = -rLim; dy <= rLim; dy++) {
                for (int dx = -rLim; dx <= rLim; dx++) {
                    double d = Math.sqrt(dx * dx + dy * dy);
                    if (d > haloR) continue;
                    if (d <= innerR) {
                        g.fill(dx, dy, dx + 1, dy + 1, 0xD816110D);
                    } else if (d <= outerR) {
                        double ang = Math.atan2(dy, dx) + Math.PI / 2.0;
                        if (ang < 0.0) ang += Math.PI * 2.0;
                        double frac = ang / (Math.PI * 2.0);
                        int base = (frac <= ratio) ? accentCol : 0x773B2D21;
                        double edge = Math.min(1.0, Math.min(outerR + 0.6 - d, d - innerR + 0.6));
                        g.fill(dx, dy, dx + 1, dy + 1, withAlpha(base, Math.max(0.0, edge)));
                    } else {
                        double shadowCov = Math.max(0.0, (haloR - d) / (haloR - outerR));
                        g.fill(dx, dy, dx + 1, dy + 1, withAlpha(0x40080503, shadowCov));
                    }
                }
            }
            g.pose().popMatrix();

            // Crisp % centered inside medallion
            g.pose().pushMatrix();
            g.pose().translate(0.0F, -2.5F);
            g.pose().scale(0.60F, 0.60F);
            int pw = font.width(pctTxt);
            g.text(font, pctTxt, -pw / 2, 0, NEST_TEXT, true);
            g.pose().popMatrix();

            // Clean pill badge for countdown directly below medallion
            g.pose().pushMatrix();
            g.pose().translate(0.0F, 14.5F);
            g.pose().scale(0.68F, 0.68F);
            int tw = font.width(timeTxt);
            fillSmoothRoundedRect(g, -tw * 0.5F - 4.0F, -2.0F, tw + 8.0F, 11.5F, 3.5F, 0xCC16110D);
            g.text(font, timeTxt, -tw / 2, 0, accentCol, true);
            g.pose().popMatrix();

            g.pose().popMatrix();
        }
    }
}
"""

FILES["com/thenest/revive/client/ReviveAnimBridge.java"] = r"""package com.thenest.revive.client;

import com.thenest.revive.NestReviveMod;
import com.zigythebird.playeranim.animation.PlayerAnimResources;
import com.zigythebird.playeranim.animation.PlayerAnimationController;
import com.zigythebird.playeranim.api.PlayerAnimationFactory;
import com.zigythebird.playeranimcore.animation.Animation;
import com.zigythebird.playeranimcore.animation.AnimationController;
import com.zigythebird.playeranimcore.animation.AnimationData;
import com.zigythebird.playeranimcore.animation.RawAnimation;
import com.zigythebird.playeranimcore.animation.layered.AnimationSnapshot;
import com.zigythebird.playeranimcore.animation.layered.modifier.AbstractFadeModifier;
import com.zigythebird.playeranimcore.api.firstPerson.FirstPersonMode;
import com.zigythebird.playeranimcore.bones.PlayerAnimBone;
import com.zigythebird.playeranimcore.bones.ToggleablePlayerAnimBone;
import com.zigythebird.playeranimcore.easing.EasingType;
import com.zigythebird.playeranimcore.enums.PlayState;
import com.zigythebird.playeranimcore.enums.State;
import java.util.Collections;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.Map;
import java.util.WeakHashMap;
import net.minecraft.resources.Identifier;
import net.minecraft.world.entity.Avatar;
import net.minecraft.world.entity.player.Player;

public final class ReviveAnimBridge {
    private static final Identifier FACTORY_ID = Identifier.fromNamespaceAndPath(NestReviveMod.MODID, "carry_anim");
    private static final Identifier ANIM_CARRY_IDLE = Identifier.fromNamespaceAndPath(NestReviveMod.MODID, "carrying_idle");
    private static final Identifier ANIM_CARRY_WALK = Identifier.fromNamespaceAndPath(NestReviveMod.MODID, "carrying_walk");
    private static final Identifier ANIM_CARRIED_IDLE = Identifier.fromNamespaceAndPath(NestReviveMod.MODID, "being_carried_idle");
    private static final Identifier ANIM_CARRIED_WALK = Identifier.fromNamespaceAndPath(NestReviveMod.MODID, "being_carried_walk");

    private static final Map<PlayerAnimationController, ReviveClient.CarryAnimState> CONTROLLERS =
            Collections.synchronizedMap(new WeakHashMap<>());
    private static final Map<Animation, RawAnimation> RAW_CACHE =
            Collections.synchronizedMap(new IdentityHashMap<>());

    private static volatile boolean registered = false;

    private static final class NestCarryController extends PlayerAnimationController {
        NestCarryController(Avatar avatar) {
            super(avatar, ReviveAnimBridge::handleState);
        }

        void startSmoothFade(int ticks) {
            removeAllModifiers();
            Map<String, ToggleablePlayerAnimBone> snap = new HashMap<>();
            for (PlayerAnimBone bone : activeBones.values()) {
                if (bone != null) {
                    snap.put(bone.getName(), new ToggleablePlayerAnimBone(bone));
                }
            }
            if (!snap.isEmpty()) {
                AbstractFadeModifier fade = AbstractFadeModifier.standardFadeIn(ticks, EasingType.EASE_IN_OUT_SINE);
                fade.setTransitionAnimation(new AnimationSnapshot(snap));
                addModifierLast(fade);
            }
        }

        void forceReset() {
            removeAllModifiers();
            stop();
            this.triggeredAnimation = null;
            this.currentRawAnimation = null;
            this.currentAnimation = null;
            this.needsAnimationReload = true;
        }

        void prepareRestart() {
            this.needsAnimationReload = true;
            this.currentRawAnimation = null;
        }
    }

    private ReviveAnimBridge() {}

    public static void init() {
        if (registered) return;
        registered = true;
        PlayerAnimationFactory.ANIMATION_DATA_FACTORY.registerFactory(FACTORY_ID, 5000, avatar -> {
            NestCarryController ctrl = new NestCarryController(avatar);
            ctrl.setFirstPersonMode(FirstPersonMode.NONE);
            CONTROLLERS.put(ctrl, ReviveClient.CarryAnimState.NONE);
            return ctrl;
        });
    }

    public static void clearAll() {
        synchronized (CONTROLLERS) {
            for (Map.Entry<PlayerAnimationController, ReviveClient.CarryAnimState> e : CONTROLLERS.entrySet()) {
                PlayerAnimationController ctrl = e.getKey();
                if (ctrl instanceof NestCarryController ncc) {
                    ncc.forceReset();
                } else if (ctrl != null && ctrl.getAnimationState() != State.STOPPED) {
                    ctrl.removeAllModifiers();
                    ctrl.stop();
                }
                e.setValue(ReviveClient.CarryAnimState.NONE);
            }
        }
    }

    public static void syncTick() {
        synchronized (CONTROLLERS) {
            for (Map.Entry<PlayerAnimationController, ReviveClient.CarryAnimState> e : CONTROLLERS.entrySet()) {
                PlayerAnimationController ctrl = e.getKey();
                if (ctrl == null) continue;
                Avatar av = ctrl.getAvatar();
                if (!(av instanceof Player player)) continue;
                ReviveClient.CarryAnimState desired = ReviveClient.getCarryAnimState(player);
                if (desired == ReviveClient.CarryAnimState.NONE && ctrl.getAnimationState() != State.STOPPED) {
                    if (ctrl instanceof NestCarryController ncc) {
                        ncc.forceReset();
                    } else {
                        ctrl.removeAllModifiers();
                        ctrl.stop();
                    }
                    e.setValue(ReviveClient.CarryAnimState.NONE);
                }
            }
        }
    }

    private static Identifier idFor(ReviveClient.CarryAnimState state) {
        return switch (state) {
            case CARRIER_IDLE -> ANIM_CARRY_IDLE;
            case CARRIER_WALK -> ANIM_CARRY_WALK;
            case CARRIED_IDLE -> ANIM_CARRIED_IDLE;
            case CARRIED_WALK -> ANIM_CARRIED_WALK;
            case NONE -> null;
        };
    }

    private static PlayState handleState(
            AnimationController controller,
            AnimationData data,
            AnimationController.AnimationSetter setter
    ) {
        if (!(controller instanceof PlayerAnimationController pac)) return PlayState.STOP;
        Avatar av = pac.getAvatar();
        if (!(av instanceof Player player)) {
            if (pac instanceof NestCarryController ncc) ncc.forceReset();
            CONTROLLERS.put(pac, ReviveClient.CarryAnimState.NONE);
            return PlayState.STOP;
        }
        ReviveClient.CarryAnimState desired = ReviveClient.getCarryAnimState(player);
        Identifier targetId = idFor(desired);
        if (targetId == null) {
            if (pac instanceof NestCarryController ncc) ncc.forceReset();
            CONTROLLERS.put(pac, ReviveClient.CarryAnimState.NONE);
            return PlayState.STOP;
        }
        Animation targetAnim = PlayerAnimResources.getAnimation(targetId);
        if (targetAnim == null) {
            CONTROLLERS.put(pac, ReviveClient.CarryAnimState.NONE);
            return PlayState.STOP;
        }

        ReviveClient.CarryAnimState prev = CONTROLLERS.getOrDefault(pac, ReviveClient.CarryAnimState.NONE);
        if (pac instanceof NestCarryController ncc) {
            if (pac.getAnimationState() != State.RUNNING) {
                // Ensure stopped controllers never skip restarting on repeat pickups
                ncc.prepareRestart();
            } else if (prev != ReviveClient.CarryAnimState.NONE && prev != desired) {
                ncc.startSmoothFade(6);
            }
        }

        CONTROLLERS.put(pac, desired);
        RawAnimation raw = RAW_CACHE.computeIfAbsent(targetAnim, a -> RawAnimation.begin().thenLoop(a));
        return setter.setAnimation(raw);
    }
}
"""

FILES["com/thenest/revive/client/ReviveExpressionsBridge.java"] = r"""package com.thenest.revive.client;

import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.util.HashMap;
import java.util.Map;
import net.minecraft.world.entity.player.Player;

public final class ReviveExpressionsBridge {
    private static volatile boolean hooked = false;
    private static volatile boolean unavailable = false;

    private ReviveExpressionsBridge() {}

    public static void ensureHooked() {
        if (hooked || unavailable) return;
        try {
            Class<?> facesCls = Class.forName("punchymoves.client.face.api.Faces");
            Class<?> hostCls = Class.forName("punchymoves.client.face.api.FaceHost");
            Method getHost = facesCls.getMethod("host");
            Method setHost = facesCls.getMethod("host", hostCls);
            Object current = getHost.invoke(null);
            if (current == null) {
                return;
            }
            if (Proxy.isProxyClass(current.getClass())) {
                InvocationHandler existing = Proxy.getInvocationHandler(current);
                if (existing instanceof NestFaceHandler) {
                    hooked = true;
                    return;
                }
            }
            Object wrapped = Proxy.newProxyInstance(
                    hostCls.getClassLoader(),
                    new Class<?>[]{hostCls},
                    new NestFaceHandler(current)
            );
            setHost.invoke(null, wrapped);
            hooked = true;
        } catch (ClassNotFoundException e) {
            unavailable = true;
        } catch (Throwable t) {
            unavailable = true;
        }
    }

    private static final class NestFaceHandler implements InvocationHandler {
        private final Object delegate;

        private NestFaceHandler(Object delegate) {
            this.delegate = delegate;
        }

        @Override
        @SuppressWarnings("unchecked")
        public Object invoke(Object proxy, Method method, Object[] args) throws Throwable {
            String name = method.getName();
            if (method.getDeclaringClass() == Object.class) {
                return switch (name) {
                    case "toString" -> "NestReviveFaceHost[" + delegate + "]";
                    case "hashCode" -> System.identityHashCode(proxy);
                    case "equals" -> args != null && args.length == 1 && args[0] == proxy;
                    default -> method.invoke(delegate, args);
                };
            }
            Object result = method.invoke(delegate, args);
            if ("faceBones".equals(name) && args != null && args.length > 0 && args[0] instanceof Player p) {
                if (ReviveClient.isPlayerCarried(p)) {
                    Map<String, float[]> out = new HashMap<>();
                    if (result instanceof Map<?, ?> m) {
                        for (Map.Entry<?, ?> e : m.entrySet()) {
                            if (e.getKey() instanceof String k && e.getValue() instanceof float[] v) {
                                out.put(k, v);
                            }
                        }
                    }
                    // FaceChannels.read reads index [1] (Y channel) on every float[]
                    out.put("face_mix", new float[]{0.0F, 1.0F, 0.0F});
                    out.put("face_look_shut", new float[]{0.0F, 1.0F, 0.0F});
                    out.put("face_blink_off", new float[]{0.0F, 1.0F, 0.0F});
                    return out;
                }
            }
            return result;
        }
    }
}
"""

def _rot_zyx_y12(rx_deg, ry_deg, rz_deg):
    rx = math.radians(-rx_deg)
    ry = math.radians(-ry_deg)
    rz = math.radians(rz_deg)
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    x1, y1, z1 = 0.0, 12.0 * cx, 12.0 * sx
    x2, y2, z2 = z1 * sy, y1, z1 * cy
    x3 = x2 * cz - y2 * sz
    y3 = x2 * sz + y2 * cz
    z3 = z2
    return (x3, y3, z3)

def _sample_vec3_map(kf_map, t):
    if not kf_map:
        return [0.0, 0.0, 0.0]
    if isinstance(kf_map, list):
        return list(kf_map)
    pts = sorted((float(k), v) for k, v in kf_map.items())
    if t <= pts[0][0]:
        return list(pts[0][1])
    if t >= pts[-1][0]:
        return list(pts[-1][1])
    for i in range(len(pts) - 1):
        t0, v0 = pts[i]
        t1, v1 = pts[i + 1]
        if t0 <= t <= t1:
            alpha = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            return [v0[j] + (v1[j] - v0[j]) * alpha for j in range(3)]
    return list(pts[-1][1])

def build_pal_animations():
    anim_src = r"C:\Users\katen\Desktop\Punchy animations Creator Folder\The_Nest_Animations"
    out = {}

    bc = json.load(open(os.path.join(anim_src, "being_carried.animation.json"), "r", encoding="utf-8"))
    for _clip_name, clip in bc.get("animations", {}).items():
        bones = clip.get("bones", {})
        if "body" in bones:
            bones["torso"] = bones.pop("body")
        if "root" in bones:
            rb = bones.pop("root")
            pos_map = rb.get("position", {})
            rot_map = rb.get("rotation", {})
            times = sorted({float(k) for k in pos_map.keys()} | {float(k) for k in rot_map.keys()})
            if not times:
                times = [0.0]
            new_pos = {}
            new_rot = {}
            for t in times:
                ts = str(round(t, 4))
                rx_pos, ry_pos, rz_pos = _sample_vec3_map(pos_map, t)
                rx, ry, rz = _sample_vec3_map(rot_map, t)
                dx, dy, dz = _rot_zyx_y12(rx, ry, rz)
                # Center across carrier's upper back matching Blockbench (-1.2 X left, -2.5 Y seat, +2.0 Z back)
                new_pos[ts] = [
                    round(rx_pos - dx - 1.2, 4),
                    round(ry_pos - 12.0 + dy - 2.5, 4),
                    round(rz_pos + dz + 2.0, 4),
                ]
                new_rot[ts] = [round(rx, 4), round(ry, 4), round(rz, 4)]
            bones["body"] = {"rotation": new_rot, "position": new_pos}
    out["assets/nest_revive/player_animations/being_carried.animation.json"] = json.dumps(bc, indent=2)

    cr = json.load(open(os.path.join(anim_src, "carrying.animation.json"), "r", encoding="utf-8"))
    cr["parents"] = {
        "head": "waist",
        "torso": "waist",
        "right_arm": "waist",
        "left_arm": "waist",
        "cape": "waist",
        "elytra": "waist",
    }
    cr["model"] = {
        "waist": {"pivot": [0, 12, 0]}
    }
    for clip_name, clip in cr.get("animations", {}).items():
        bones = clip.get("bones", {})
        if "body" in bones:
            bones["torso"] = bones.pop("body")
        if "head" in bones and "position" in bones["head"] and isinstance(bones["head"]["position"], dict):
            torso_pos = bones.get("torso", {}).get("position", {})
            h_pos = bones["head"]["position"]
            for ts, hv in list(h_pos.items()):
                bv = torso_pos.get(ts)
                ny = round((bv[1] - 0.15) if isinstance(bv, list) else (hv[1] - 2.15), 4)
                h_pos[ts] = [hv[0], ny, -2.25]
        if "waist" not in bones:
            t_len = str(clip.get("animation_length", 2.4))
            bones["waist"] = {
                "rotation": {"0.0": [0, 0, 0], t_len: [0, 0, 0]},
                "position": {"0.0": [0, 0, 0], t_len: [0, 0, 0]},
            }
        if clip_name == "carrying_idle":
            t_len = str(clip.get("animation_length", 2.4))
            for leg in ("right_leg", "left_leg"):
                lb = bones.setdefault(leg, {})
                if "rotation" not in lb:
                    lb["rotation"] = {"0.0": [0, 0, 0], t_len: [0, 0, 0]}
    out["assets/nest_revive/player_animations/carrying.animation.json"] = json.dumps(cr, indent=2)
    return out

java_paths = []
for rel, content in FILES.items():
    full = os.path.join(SRC_DIR, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    java_paths.append(full)

cp_jars = [MC_PATCHED, NF_UNIV]
cp_jars.extend(glob.glob(os.path.join(ROOT, "pack", "mods", "PlayerAnimationLibMerged*.jar")))
for pattern in [
    "net/neoforged/**/*.jar",
    "com/mojang/**/*.jar",
    "io/netty/**/*.jar",
    "org/joml/**/*.jar",
    "com/google/guava/**/*.jar",
    "org/slf4j/**/*.jar",
    "it/unimi/dsi/**/*.jar",
]:
    cp_jars.extend(glob.glob(os.path.join(LIB_ROOT, pattern), recursive=True))

cp_str = ";".join(dict.fromkeys(cp_jars)).replace("\\", "/")
cp_file = os.path.join(WORK, "cp.txt")
with open(cp_file, "w", encoding="utf-8") as f:
    f.write(f'-cp "{cp_str}"\n')
    for jp in java_paths:
        f.write(f'"{jp.replace(chr(92), "/")}"\n')

cmd = [JAVAC, "-encoding", "UTF-8", "--release", "25", "-d", CLS_DIR, f"@{cp_file}"]
res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
if res.returncode != 0:
    print("JAVAC FAILED:\n", res.stdout, res.stderr)
    raise SystemExit(res.returncode)
print("JAVAC SUCCEEDED!")

pal_anims = build_pal_animations()
out_jar = os.path.join(WORK, "nest_revive-1.0.0-neoforge-26.3.jar")
with zipfile.ZipFile(out_jar, "w", zipfile.ZIP_DEFLATED) as zf:
    zf.writestr("META-INF/neoforge.mods.toml", MODS_TOML)
    zf.writestr("META-INF/accesstransformer.cfg", ACCESS_TRANSFORMER_CFG)
    for res_path, res_text in pal_anims.items():
        zf.writestr(res_path, res_text)
    for root_dir, _dirs, filenames in os.walk(CLS_DIR):
        for fn in filenames:
            full = os.path.join(root_dir, fn)
            rel = os.path.relpath(full, CLS_DIR).replace("\\", "/")
            zf.write(full, rel)

targets = [
    r"C:\Users\katen\Desktop\TheNest VanillaEditon Server\mods\nest_revive-1.0.0-neoforge-26.3.jar",
    r"C:\Users\katen\curseforge\minecraft\Instances\The Nest Vanilla Edition\mods\nest_revive-1.0.0-neoforge-26.3.jar",
    r"c:\Users\katen\Desktop\Minecraft Modpack\overrides\mods\nest_revive-1.0.0-neoforge-26.3.jar",
    r"c:\Users\katen\Desktop\Minecraft Modpack\pack\mods\nest_revive-1.0.0-neoforge-26.3.jar",
    os.path.expandvars(r"%LOCALAPPDATA%\TheNestVanilla\instance\mods\nest_revive-1.0.0-neoforge-26.3.jar"),
]
for dst in targets:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        shutil.copy2(out_jar, dst)
        print("Installed:", dst, os.path.getsize(dst), "bytes")
    except PermissionError:
        print("LOCKED (in use, restart to apply):", dst)
