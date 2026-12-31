import contextlib, os, signal, subprocess


@contextlib.contextmanager
def ending_with_controller(group):
    """A host that ends the controller must not leave its check running, because the next verify could overlap it.

    The group holds the process group ID while the check runs. SIGKILL cannot be handled."""
    received=[]
    def stop(number,frame):
        received.append(number)
        end_group(group)
    previous={}
    for number in (signal.SIGTERM,signal.SIGHUP):
        # An ignored signal, as under nohup, stays ignored; only the main thread may set handlers.
        if signal.getsignal(number) is signal.SIG_DFL:
            with contextlib.suppress(ValueError):previous[number]=signal.signal(number,stop)
    try:yield received
    finally:
        for number,handler in previous.items():signal.signal(number,handler)
    if received:raise SystemExit(128+received[0])


def end_group(group):
    for identifier in group:
        with contextlib.suppress(ProcessLookupError):os.killpg(identifier,signal.SIGKILL)


def supervised_process(cmd,cwd,quiet,timeout,output=None):
    group=[]
    with ending_with_controller(group) as received:
        return run_group(cmd,cwd,quiet,timeout,output,group,received)


def run_group(cmd,cwd,quiet,timeout,output,group,received):
    process=subprocess.Popen(cmd,cwd=cwd,stdin=subprocess.DEVNULL,
        stdout=output or (subprocess.DEVNULL if quiet else None),
        stderr=subprocess.STDOUT if output else (subprocess.DEVNULL if quiet else None),
        start_new_session=True)
    group.append(process.pid)
    if received:end_group(group)
    try:
        try:status=process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:os.killpg(process.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:process.wait(timeout=.2)
            except subprocess.TimeoutExpired:pass
            raise
        return subprocess.CompletedProcess(cmd,status)
    finally:
        # Verification must not leave asynchronous work running after completion.
        try:os.killpg(process.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        process.wait()
        group.clear()

