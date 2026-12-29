import Object3D, { type ObjectName } from '@/components/ui/Object3D'

const ORBIT: ObjectName[] = ['jar', 'cable', 'bowl', 'parcel']

/** While the agent searches, products circle it. For the other steps it holds the order at the gate. */
export default function AgentAtWork({ text, searching }: { text: string; searching: boolean }) {
  return (
    <div className="flex items-center gap-6 ml-9 py-2">
      <div className="work-stage" aria-hidden="true">
        <Object3D name={searching ? 'agent' : 'gate'} size={76} className="work-middle" />
        {(searching ? ORBIT : ORBIT.slice(3)).map((name, i) => (
          <span key={name} className={searching ? 'work-orbit' : 'work-wait'} style={{ animationDelay: `${i * -0.65}s` }}><Object3D name={name} size={38} /></span>
        ))}
      </div>
      <span className="text-sm font-medium text-[var(--text-secondary)]">{text}</span>
    </div>
  )
}
