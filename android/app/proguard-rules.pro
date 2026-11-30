# kotlinx.serialization: keep generated serializers for the wire DTOs in :core
-keepattributes *Annotation*, InnerClasses
-keep,includedescriptorclasses class app.sentinel.core.**$$serializer { *; }
-keepclassmembers class app.sentinel.core.** { *** Companion; }
-keepclasseswithmembers class app.sentinel.core.** { kotlinx.serialization.KSerializer serializer(...); }
