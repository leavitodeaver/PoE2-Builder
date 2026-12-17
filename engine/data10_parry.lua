-- (PBEXPORT9) WRITTEN by tools/pbexport/weapon_parry10.py from game-27464856 (game build 27464856): the
-- game's weapon Parry skills, built on PoB's own ParryPlayer by engine/data10_patch.lua (its note).
return {
	build = "27464856",
	from = "ParryPlayer",
	skills = {
		["ParrySwordTwoHandPlayer"] = { file = "other", grant = "local_grants_skill_parry_two_handed_sword", carriers = { "SwordImplicitGrantsTwoHandParry1" },
			bases = { "Balanced Longsword", "Flourished Longsword" },
			offHand = false,
			constantStats = { { "movement_speed_+%_final_while_performing_action", -60 }, { "movement_speed_acceleration_+%_per_second_while_performing_action", 160 }, { "movement_speed_while_performing_action_locked_duration_%", 50 }, { "base_maximum_active_block_distance_for_non_projectiles", 10 }, { "base_maximum_active_block_distance_for_projectiles", 15 }, { "active_skill_hit_damage_stun_multiplier_+%_final", 400 }, { "active_skill_heavy_stun_decay_after_action_delay_ms", 2000 }, { "stun_threshold_+%_final_while_performing_action", -20 }, { "active_skill_override_turn_duration_ms", 100 }, { "melee_strike_bonus_attack_distance", 0 } },
			dropStats = { "off_hand_minimum_added_physical_damage_per_5_shield_armour_and_evasion_rating", "off_hand_maximum_added_physical_damage_per_5_shield_armour_and_evasion_rating" },
			dropTypes = { "ReadiedSkill", "ShieldSkill" },
			addTypes = {  },
			critChance = {  },
			baseMultiplier = { [1] = 0.5, [2] = 0.55, [3] = 0.6, [4] = 0.66, [5] = 0.71, [6] = 0.76, [7] = 0.81, [8] = 0.86, [9] = 0.9, [10] = 0.94, [11] = 0.99, [12] = 1.03, [13] = 1.08, [14] = 1.13, [15] = 1.18, [16] = 1.23, [17] = 1.28, [18] = 1.34, [19] = 1.39, [20] = 1.45, [21] = 1.51, [22] = 1.58, [23] = 1.64, [24] = 1.71, [25] = 1.78, [26] = 1.86, [27] = 1.93, [28] = 2.02, [29] = 2.1, [30] = 2.19, [31] = 2.28, [32] = 2.38, [33] = 2.48, [34] = 2.58, [35] = 2.69, [36] = 2.8, [37] = 2.92, [38] = 3.04, [39] = 3.17, [40] = 3.3 } },
		["ParryDaggerPlayer"] = { file = "other", grant = "local_grants_skill_parry_dagger_if_offhand", carriers = { "DaggerImplicitGrantsOffHandParry1" },
			bases = { "Parrying Dagger" },
			offHand = true,
			constantStats = { { "movement_speed_+%_final_while_performing_action", -40 }, { "movement_speed_acceleration_+%_per_second_while_performing_action", 160 }, { "movement_speed_while_performing_action_locked_duration_%", 50 }, { "base_maximum_active_block_distance_for_non_projectiles", 10 }, { "base_maximum_active_block_distance_for_projectiles", 15 }, { "active_skill_hit_damage_stun_multiplier_+%_final", 400 }, { "active_skill_heavy_stun_decay_after_action_delay_ms", 2000 }, { "stun_threshold_+%_final_while_performing_action", -20 }, { "active_skill_override_turn_duration_ms", 100 }, { "melee_strike_bonus_attack_distance", 0 } },
			dropStats = { "off_hand_minimum_added_physical_damage_per_5_shield_armour_and_evasion_rating", "off_hand_maximum_added_physical_damage_per_5_shield_armour_and_evasion_rating" },
			dropTypes = { "ReadiedSkill", "ShieldSkill" },
			addTypes = { "DualWieldOnly", "OnlyGrantedFromOffhand" },
			critChance = {  },
			baseMultiplier = { [1] = 0.3, [2] = 0.33, [3] = 0.36, [4] = 0.4, [5] = 0.43, [6] = 0.46, [7] = 0.49, [8] = 0.52, [9] = 0.54, [10] = 0.57, [11] = 0.59, [12] = 0.62, [13] = 0.65, [14] = 0.68, [15] = 0.71, [16] = 0.74, [17] = 0.77, [18] = 0.8, [19] = 0.84, [20] = 0.87, [21] = 0.91, [22] = 0.94, [23] = 0.98, [24] = 1.03, [25] = 1.07, [26] = 1.11, [27] = 1.16, [28] = 1.21, [29] = 1.26, [30] = 1.31, [31] = 1.37, [32] = 1.43, [33] = 1.49, [34] = 1.55, [35] = 1.61, [36] = 1.68, [37] = 1.75, [38] = 1.83, [39] = 1.9, [40] = 1.98 } },
	},
}
