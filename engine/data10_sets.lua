-- (R10 MODEL20) WRITTEN by tools/pbexport/extra_sets10.py from game-27335028 (game build 27335028): stat sets
-- the 1.0 game gives these skills that PoB's export templates don't name. Read by engine/data10_patch.lua.
return {
	build = "27335028",
	skills = {
		["AcidicConcoctionPlayer"] = { file = "other", have = 1, add = {
			{ id = "AcidicConcoctionCloudPlayer", label = "Gas Cloud",
				baseEffectiveness = 1, incrementalEffectiveness = 0.0549999997019768,
				baseFlags = { attack = true, area = true, duration = true },
				constantStats = { { "active_skill_base_secondary_area_of_effect_radius", 15 }, { "base_skill_effect_duration", 6000 }, { "poisonous_concoction_damage_+%_final_per_active_poison_consumed", 30 }, { "poisonous_concoction_area_of_effect_+%_final_per_active_poison_consumed", 30 }, { "active_skill_ground_effect_radius_+%_final_per_second", 20 }, { "active_skill_ground_effect_radius_+%_final_per_second_max", 80 } },
				stats = { "is_area_damage", "display_fake_attack_hit_gas_poison", "display_skill_poisons_without_hit" },
				ignored = { "active_skill_base_area_of_effect_radius", "flask_throw_base_charges_used", "poisons_you_inflict_can_stack_infintely" },
				baseMultiplier = { [1] = 1.6, [2] = 1.76, [3] = 1.95, [4] = 2.14, [5] = 2.32, [6] = 2.51, [7] = 2.71, [8] = 2.91, [9] = 3.09, [10] = 3.29, [11] = 3.5, [12] = 3.73, [13] = 3.98, [14] = 4.26, [15] = 4.56, [16] = 4.89, [17] = 5.24, [18] = 5.64, [19] = 6.06, [20] = 6.53, [21] = 7.04, [22] = 7.58, [23] = 8.17, [24] = 8.8, [25] = 9.48, [26] = 10.21, [27] = 11, [28] = 11.85, [29] = 12.77, [30] = 13.75, [31] = 14.82, [32] = 15.96, [33] = 17.2, [34] = 18.52, [35] = 19.96, [36] = 21.5, [37] = 23.16, [38] = 24.95, [39] = 26.88, [40] = 28.96 } },
			{ id = "AcidicConcoctionCloudExplosionPlayer", label = "Explosion",
				baseEffectiveness = 1, incrementalEffectiveness = 0.0549999997019768,
				baseFlags = { attack = true, area = true },
				constantStats = { { "active_skill_base_physical_damage_%_to_convert_to_fire", 100 } },
				stats = { "is_area_damage", "display_statset_hide_usage_stats" },
				ignored = { "active_skill_base_area_of_effect_radius", "flask_throw_base_charges_used", "poisons_you_inflict_can_stack_infintely" },
				baseMultiplier = { [1] = 1.8, [2] = 1.99, [3] = 2.19, [4] = 2.4, [5] = 2.61, [6] = 2.83, [7] = 3.05, [8] = 3.27, [9] = 3.47, [10] = 3.7, [11] = 3.94, [12] = 4.2, [13] = 4.48, [14] = 4.79, [15] = 5.13, [16] = 5.5, [17] = 5.9, [18] = 6.34, [19] = 6.82, [20] = 7.35, [21] = 7.92, [22] = 8.53, [23] = 9.19, [24] = 9.9, [25] = 10.66, [26] = 11.49, [27] = 12.38, [28] = 13.33, [29] = 14.36, [30] = 15.47, [31] = 16.67, [32] = 17.96, [33] = 19.35, [34] = 20.84, [35] = 22.45, [36] = 24.19, [37] = 26.06, [38] = 28.07, [39] = 30.24, [40] = 32.58 } },
		} },
	},
}
