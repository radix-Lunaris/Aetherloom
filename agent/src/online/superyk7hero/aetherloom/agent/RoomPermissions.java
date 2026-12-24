package online.superyk7hero.aetherloom.agent;

import java.lang.instrument.ClassFileTransformer;
import java.security.ProtectionDomain;
import org.objectweb.asm.*;

/** Session-only policy. Never rewrite the world's allowCommands or the operator list. */
public final class RoomPermissions implements ClassFileTransformer {
    private final String list, op, permissions;
    public RoomPermissions(String mapping) {
        String[] names=mapping.split(",");
        list=names[0];op=names[1];permissions=names[2];
    }
    public byte[] transform(ClassLoader loader,String name,Class<?> old,ProtectionDomain domain,byte[] bytes) {
        boolean server="net/minecraft/server/MinecraftServer".equals(name);
        if(!server && !list.equals(name))return null;
        ClassReader reader=new ClassReader(bytes);
        ClassWriter writer=new ClassWriter(reader,ClassWriter.COMPUTE_MAXS);
        final boolean[] found={false};
        reader.accept(new ClassVisitor(Opcodes.ASM9,writer) {
            @Override public MethodVisitor visitMethod(int access,String key,String desc,String signature,String[] exceptions) {
                MethodVisitor visitor=super.visitMethod(access,key,desc,signature,exceptions);
                if((access&Opcodes.ACC_STATIC)!=0 || !(server?permissions:op).equals(key)
                    || !desc.equals("(Lcom/mojang/authlib/GameProfile;)"+(server?"I":"Z")))return visitor;
                // Keep the original method's notifications and stack map frames.
                return new MethodVisitor(Opcodes.ASM9,visitor) {
                    @Override public void visitInsn(int opcode) {
                        if(opcode==Opcodes.IRETURN){
                            found[0]=true;
                            super.visitVarInsn(Opcodes.ALOAD,1);
                            super.visitMethodInsn(Opcodes.INVOKESTATIC,LoaderTransformer.HOOK,"lanPermission","(ILjava/lang/Object;)I",false);
                        }
                        super.visitInsn(opcode);
                    }
                };
            }
        },0);
        if(!found[0])return null;
        System.out.println("AETHERLOOM_AGENT_ROOM_NO_OP "+name);
        return writer.toByteArray();
    }
}
