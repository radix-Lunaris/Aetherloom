package online.superyk7hero.aetherloom.agent;

import java.lang.instrument.ClassFileTransformer;
import java.security.ProtectionDomain;
import org.objectweb.asm.*;

/** Install the signed texture before the integrated server sends player info. */
public final class PlayerSkinTransformer implements ClassFileTransformer {
    public byte[] transform(ClassLoader loader, String name, Class<?> old, ProtectionDomain domain, byte[] bytes) {
        if(!"net/minecraft/server/players/PlayerList".equals(name))return null;
        ClassReader reader=new ClassReader(bytes);
        ClassWriter writer=new ClassWriter(reader,ClassWriter.COMPUTE_MAXS);
        reader.accept(new ClassVisitor(Opcodes.ASM9,writer) {
            @Override public MethodVisitor visitMethod(int access,String name,String descriptor,String signature,String[] exceptions) {
                MethodVisitor visitor=super.visitMethod(access,name,descriptor,signature,exceptions);
                if((access&Opcodes.ACC_STATIC)!=0 || !descriptor.startsWith("(Lnet/minecraft/network/Connection;Lnet/minecraft/server/level/ServerPlayer;")
                        || !descriptor.endsWith(")V"))return visitor;
                return new MethodVisitor(Opcodes.ASM9,visitor) {
                    @Override public void visitCode() {
                        super.visitCode();
                        super.visitVarInsn(Opcodes.ALOAD,2);
                        super.visitMethodInsn(Opcodes.INVOKESTATIC,LoaderTransformer.HOOK,"attachSkin","(Ljava/lang/Object;)V",false);
                    }
                };
            }
        },0);
        return writer.toByteArray();
    }
}
