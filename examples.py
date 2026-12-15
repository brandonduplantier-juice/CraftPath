"""Reproducible examples. The bow is a synthetic clipboard example, not a listing."""
QUIVER = """Item Class: Quivers
Rarity: Rare
Demon Needle
Serrated Quiver
--------
Requires Level: 65
Item Level: 82
--------
Attacks have 17% chance to Maim on Hit (implicit)
--------
Adds 15 to 22 Cold Damage to Attacks
39% increased Damage with Bow Skills
38% increased Projectile Speed
33% increased Critical Hit Chance for Attacks
Gain 25 Mana per Enemy Killed
+1 to Level of all Projectile Skills"""

BOW = """Item Class: Bows
Rarity: Rare
Winter Flight
Warmonger Bow
--------
Physical Damage: 206-326 (augmented)
Elemental Damage: 44-68 (augmented)
Attacks per Second: 1.38 (augmented)
--------
Item Level: 82
--------
Adds 25(21-31) to 44(36-53) Physical Damage
155% increased Physical Damage
Adds 44 to 68 Cold Damage
15% increased Attack Speed"""

PARTIAL = """Item Class: Quivers
Rarity: Rare
Frost Nock
Primed Quiver
--------
Item Level: 82
--------
9% increased Attack Speed (implicit)
--------
+1 to Level of all Projectile Skills
15% increased Attack Speed
38% increased Projectile Speed"""

PRESETS = {
    "quiver": [
        {"id": "IncreasedAttackSpeed4", "status": "required"},
        {"id": "GlobalProjectileSkillGemLevel1", "status": "required"},
        {"id": "AddedColdDamage7", "status": "required"},
        {"id": "DamageWithBows5", "status": "required"},
        {"id": "ProjectileSpeed5", "status": "required"},
        {"id": "AttackCriticalStrikeChance5", "status": "optional"},
    ],
    "bow": [
        {"id": "LocalAddedPhysicalDamage7", "status": "required"},
        {"id": "LocalIncreasedPhysicalDamagePercent6", "status": "required"},
        {"id": "LocalIncreasedAttackSpeed4", "status": "required"},
        {"id": "LocalAddedColdDamage8", "status": "preferred"},
        {"id": "GlobalProjectileSkillGemLevelWeapon3", "status": "preferred"},
        {"id": "AdditionalArrowChance2", "status": "optional"},
    ]
}
