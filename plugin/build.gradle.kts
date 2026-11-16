// SPDX-License-Identifier: GPL-2.0-or-later
// Sunroom: GPU photo rendering plugin for Sweet Home 3D. See docs/decisions.md (P-001).

plugins {
    java
}

group = "sh3dgpu"
version = "0.1.0"

// Compile and test with JDK 11; emit Java 8 bytecode because stock Linux SH3D bundles
// JRE 8u202 (build.xml:58). Decided 16 Nov 2026, docs/decisions.md.
java {
    toolchain { languageVersion.set(JavaLanguageVersion.of(11)) }
}
tasks.withType<JavaCompile>().configureEach {
    options.release.set(8)
    options.encoding = "UTF-8"
}

// SH3D jars. Machine-specific paths come from ~/.gradle/gradle.properties
// (sunroom.sh3dJar, sunroom.java3dDir); otherwise fall back to the source build in
// ../out/sh3d-build (CLAUDE.md, "Build SH3D from vendor source").
val sourceBuild = rootDir.resolve("../out/sh3d-build")
val sh3dJar = file(providers.gradleProperty("sunroom.sh3dJar")
    .getOrElse(sourceBuild.resolve("build/SweetHome3D.jar").path))
val java3dDir = file(providers.gradleProperty("sunroom.java3dDir")
    .getOrElse(sourceBuild.resolve("lib").path))
require(sh3dJar.isFile) {
    "SweetHome3D.jar not found at $sh3dJar. Set sunroom.sh3dJar in ~/.gradle/gradle.properties (see CLAUDE.md)."
}
val sh3d = files(sh3dJar) + fileTree(java3dDir) { include("j3dcore.jar", "j3dutils.jar", "vecmath.jar") }

repositories {
    mavenCentral()
}

dependencies {
    compileOnly(sh3d)   // provided by SH3D at runtime; never packed into the .sh3p
}

tasks.processResources {
    val pluginVersion = project.version.toString()
    inputs.property("version", pluginVersion)
    filesMatching("ApplicationPlugin.properties") { expand("version" to pluginVersion) }
}

tasks.jar {
    archiveBaseName.set("Sunroom")
    archiveExtension.set("sh3p")   // a .sh3p is a JAR
    from(layout.projectDirectory.file("LICENSE")) { into("META-INF") }
}

// Integration tests load the built .sh3p with SH3D's own PluginManager. Their classpath
// deliberately excludes the plugin's compiled classes, so SH3D must find everything inside
// the .sh3p, exactly as in a real install.
val integrationTest: SourceSet = sourceSets.create("integrationTest")
dependencies {
    "integrationTestImplementation"(sh3d)
    "integrationTestImplementation"(platform("org.junit:junit-bom:5.14.4"))
    "integrationTestImplementation"("org.junit.jupiter:junit-jupiter")
    "integrationTestImplementation"("com.fasterxml.jackson.core:jackson-databind:2.23.0")
    "integrationTestRuntimeOnly"("org.junit.platform:junit-platform-launcher")
}
val sh3p = tasks.jar.flatMap { it.archiveFile }
val integrationTestTask = tasks.register<Test>("integrationTest") {
    description = "Loads the built .sh3p into SH3D's PluginManager (AC-03-1, AC-03-2)."
    group = "verification"
    testClassesDirs = integrationTest.output.classesDirs
    classpath = integrationTest.runtimeClasspath
    useJUnitPlatform()
    inputs.file(sh3p)
    val thresholds = rootDir.resolve("../config/thresholds.json")
    inputs.file(thresholds)
    systemProperty("sunroom.version", project.version.toString())
    systemProperty("sunroom.thresholds", thresholds.absolutePath)
    doFirst { systemProperty("sunroom.sh3p", sh3p.get().asFile.absolutePath) }
}
tasks.check { dependsOn(integrationTestTask) }
