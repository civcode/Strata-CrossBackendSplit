#!/usr/bin/env python3
"""Report 0196: does a split engine end by itself when its server is stopped twice, or its terminal is closed, in the middle of an answer?

    0196-stop.py run CONFIG.json OUT.json ctrlc|close      one test on a real (pseudo) terminal

It starts the server as in a terminal window, asks for a long answer, and 5 seconds after its first token either presses Ctrl+C twice, a second apart, or closes the
terminal.  Then it waits (up to 5 minutes) and sends nothing more.  A server that wants to force-kill its engine is only allowed to ask it to end (SIGTERM), and it is
noted: kill_calls.  Exit 0: the engine ended by itself, before the server, without that; 1: not so; 2: the test did not come to the stop; 3: still running (start nothing more)."""
import json, os, pty, runpy, select, signal, subprocess, sys, threading, time, types, urllib.request
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
PORT = 8099

if sys.argv[1:2] == ['--server']:                        # the server's process: Popen.kill is noted and asks instead
    note = Path(sys.argv[2])
    def kill(p):
        with open(note, 'a') as f: f.write(f'{time.time():.3f} {Path(str(p.args[0] if isinstance(p.args, (list, tuple)) else p.args)).name}\n')
        p.terminate()
    subprocess.Popen.kill = kill
    sys.argv = sys.argv[3:]
    sys.path.insert(0, str(R))
    sys.exit(runpy.run_path(sys.argv[0])['main']())

sys.path[:0] = [str(R / 'mixed_split/tools'), str(R / 'serve')]
import after_run, bench_set, mixed_split_common as msc

def engines():
    return [x for x in after_run.leftovers() if x.startswith('engine')]

def run(cfg, out, how):
    kills = out.with_suffix('.kills')
    kills.unlink(missing_ok=True)
    fd_arena = bench_set.memfd_arena(cfg)
    msc.reset_ignored_signals()
    command = [bench_set.python(), str(here), '--server', str(kills), str(R / 'serve/server.py'), '--engine', 'strata', '--config', str(cfg), '--port', str(PORT)]
    pid, tty = pty.fork()
    if pid == 0:
        msc.reset_ignored_signals(for_exec=True); signal.signal(signal.SIGHUP, signal.SIG_DFL)
        msc.force_sdma_off(os.environ)
        os.chdir(R); os.execv(command[0], command)
    status, gone, screen, first = [], [], [], []
    def poll():
        if not status:
            p, s = os.waitpid(pid, os.WNOHANG)
            if p: status.append(os.waitstatus_to_exitcode(s))
        return status[0] if status else None
    def reader():
        while not gone:
            if not select.select([tty], [], [], .1)[0]: continue
            try: b = os.read(tty, 4096)
            except OSError: return
            if not b: return
            screen.append(b)
    th = threading.Thread(target=reader, daemon=True); th.start()
    res = {'how': how}
    def finish(rc):
        res.update(server_exit=poll(), screen=b''.join(screen).decode(errors='replace')[-1500:].replace(str(Path.home()), '~'), kill_calls=kills.read_text().splitlines() if kills.is_file() else [])
        out.write_text(json.dumps(res, indent=1) + '\n')
        if fd_arena is not None and poll() is not None: os.close(fd_arena)
        print(f"{out.stem}: " + ', '.join(f'{k} {v}' for k, v in res.items() if k != 'screen'), flush=True)
        return rc
    def wait_end(limit):
        t, e = time.time(), None
        while time.time() - t < limit:
            if e is None and not engines(): e = time.time()
            if poll() is not None: return e, time.time()
            time.sleep(.05)
        return e, None
    def ask():
        body = {'model': 'strata', 'messages': [{'role': 'user', 'content': 'Write a story of at least 6,000 words about a lighthouse.'}], 'max_tokens': 8000, 'temperature': 0, 'presence_penalty': 0, 'stream': True,
                'chat_template_kwargs': {'enable_thinking': False}}
        try:
            with urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{PORT}/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=600) as r:
                for line in r:
                    if line.startswith(b'data: {') and b'"content"' in line: first.append(time.time())
        except Exception as e: res['request'] = type(e).__name__
    if not bench_set.ready(types.SimpleNamespace(poll=poll)):
        res['error'] = 'the server did not become ready'
        if poll() is None: os.kill(pid, signal.SIGINT); wait_end(300)
        return finish(3 if poll() is None else 2)
    threading.Thread(target=ask, daemon=True).start()
    t = time.time()
    while len(first) < 5 and time.time() - t < 120 and poll() is None: time.sleep(.05)
    if len(first) < 5:
        res['error'] = 'no answer began'
        if poll() is None: os.kill(pid, signal.SIGINT); wait_end(300)
        return finish(3 if poll() is None else 2)
    time.sleep(5)
    if how == 'ctrlc':
        t0 = time.time(); os.write(tty, b'\x03'); time.sleep(1)
        res['engines_at_the_second_press'] = len(engines())
        try: os.write(tty, b'\x03')
        except OSError: res['second'] = 'the server had ended already'
    else:
        gone.append(1); th.join(); t0 = time.time(); os.close(tty)
    res['tokens_before_the_stop'] = sum(x <= t0 for x in first)
    e, s = wait_end(300)
    res.update(engine_ended_after_s=None if e is None else round(e - t0, 2), server_ended_after_s=None if s is None else round(s - t0, 2))
    if s is None: return finish(3)
    rc = finish(0)
    return 0 if e is not None and e <= s and not res['kill_calls'] and not engines() else 1

if __name__ == '__main__':
    if len(sys.argv) != 5 or sys.argv[1] != 'run' or sys.argv[4] not in ('ctrlc', 'close'): raise SystemExit(__doc__)
    sys.exit(run(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), sys.argv[4]))
