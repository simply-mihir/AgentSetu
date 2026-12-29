import { Component, type ReactNode } from 'react'

/** If the scene fails, the picture takes its place and the page works as before. */
export class Quiet extends Component<{ children: ReactNode; instead: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() { return this.state.failed ? this.props.instead : this.props.children }
}
