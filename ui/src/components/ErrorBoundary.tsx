import { Component } from 'react';
import type { ReactNode } from 'react';
import { reportError } from '../telemetry';

export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error) {
    reportError(error); // name only, never the message or stack
  }

  render() {
    if (this.state.failed) {
      return (
        <div role="alert">
          <h1>Something went wrong</h1>
          <p>Please reload the page. If it keeps happening, tell your city office.</p>
        </div>
      );
    }
    return this.props.children;
  }
}
