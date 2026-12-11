plugins {
    java
    id("net.neoforged.moddev") version "2.0.78"
}

group = property("mod_group_id") as String
version = property("mod_version") as String

base {
    archivesName.set(property("mod_id") as String)
}

neoForge {
    version = property("neo_version") as String
}

dependencies {
    implementation("org.jetbrains:annotations:24.1.0")
    testImplementation("org.junit.jupiter:junit-jupiter:5.10.2")
}
