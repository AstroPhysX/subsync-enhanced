from collections import namedtuple
from typing import Iterable
import time
import threading
from subsync.settings import settings
from subsync.error import Error
from subsync.synchro.input import LinkedRef

import logging
logger = logging.getLogger(__name__)


__pdoc__ = {
        'SyncJobResult.success': 'Whether synchronization succeeded.',
        'SyncJobResult.terminated': 'Whether synchronization was terminated with `SyncController.terminate`.',
        'SyncJobResult.path': 'Where output subtitles was saved. `None` if subtites was not saved automatically.',

        'SyncStatus.correlated': 'Whether subtitles are correlated and ready to be saved.',
        'SyncStatus.maxChange': 'Maximum time delta that was applied for a single subtitle line, in seconds.',
        'SyncStatus.progress': 'Progress estimation, between 0 and 1.',
        'SyncStatus.factor': 'Correlation factor, between 0 and 1.',
        'SyncStatus.points': 'Number of synchronization points.',
        'SyncStatus.formula': 'Mathematical formula used for synchronization.',
        'SyncStatus.effort': 'Current effort spent for synchronization, between 0 and 1 or -1 if not yet correlated.',
        }


SyncJobResult = namedtuple('SyncJobResult', [
    'success',
    'terminated',
    'path',
    ])
SyncJobResult.__doc__ = """Result of single synchronization task."""


SyncStatus = namedtuple('SyncStatus', [
    'correlated',
    'maxChange',
    'progress',
    'factor',
    'points',
    'formula',
    'effort',
])
SyncStatus.__doc__ = """Synchronization status.

Notes
-----
`correlated` set to `True` does not necessary mean that correlation is done -
we could yet get better fix.
In interactive mode, subtitles could be saved when `correlated` is set.
"""


class SyncController(object):
    """Synchronization controller.

    Controls subtitle synchronization process. Synchronization is performed
    asynchronously in separate threads controlled internally. Status is reported
    by optional callbacks.
    """

    def __init__(self, listener=None, **kw):
        """
        Parameters
        ----------
        listener: object, optional
            Object with methods named as following callback parameters.
        onJobStart: callable(task), optional
            Called when the task synchronization starts.
        onJobEnd: callable(task, status, result), optional
            Called when the task synchronization ends.
        onJobUpdate: callable(task, status), optional
            Called periodically during synchronization to report current state.
        onFinish: callable(terminated), optional
            Called when synchronizer ends its work - either all tasks are
            processed or synchronization was terminated;
        onError: callable(task, source, error), optional
            Called to report non-terminal errors. Non-terminal errors are errors
            not causing synchronizer to stop, but could impact results, e.g. audio
            decoding errors.

        Notes
        -----
        Callbacks arguments:

        - task : `subsync.synchro.SyncTask` - object passed to
            `SyncController.synchronize`;
        - status : `SyncStatus` - object reflecting current synchronization state;
        - result : `SyncJobResult`;
        - terminated : `bool` - whether synchronization was terminated;
        - source : `str` - error source, could be 'sub' or 'ref' for
            subtitle/reference extractor or 'core';
        - error - exception instance.
        """
        self._onJobStart = kw.get('onJobStart', getattr(listener, 'onJobStart', lambda task: None))
        self._onJobPhase = getattr(listener, "onJobPhase", lambda task, phase, elapsed: None)
        self._onJobAction = getattr(listener, "onJobAction", lambda task, action: None)
        self._onJobInit = kw.get('onJobInit', getattr(listener, 'onJobInit', lambda task: None))
        self._onJobEnd = kw.get('onJobEnd', getattr(listener, 'onJobEnd', lambda task, status, result: None))
        self._onJobUpdate = kw.get('onJobUpdate', getattr(listener, 'onJobUpdate', lambda task, status: None))
        self._onFinish = kw.get('onFinish', getattr(listener, 'onFinish', lambda terminated: None))
        self._onError = kw.get('onError', getattr(listener, 'onError', lambda task, source, error: None))

        self._options = settings().getSynchronizationOptions()
        self._thread = None
        self._semaphore = threading.Semaphore()
        self._sync = None
        self._terminated = False
        self._actionLock = threading.Lock()
        self._activeTask = None
        self._action = None
        self._acceptAction = False
        self._queueLock = threading.Lock()
        self._queue = None

    def configure(self, **kw):
        """Override default synchronization options.

        Parameters
        ----------
        maxPointDist: float, optional
            Maximum acceptable synchronization error, in seconds (default 2).
        minPointsNo: int, optional
            Minimum synchronization points no (default 20).
        outputCharEnc: str or None, optional
            Output character encoding, `None` for the same encoding as input
            subtitles (default 'UTF-8').
        windowSize: float, optional
            Synchronization window, in seconds. Timestamps will be corrected
            no more than this value (default 1800).
        minWordProb: float, optional
            Minimum speech recognition score, between 0 and 1 (default 0.3).
        jobsNo: int or None, optional
            Number of concurent synchronization threads, `None` for auto
            (default `None`).
        minWordLen: int, optional
            Minumum word length, in letters. Shorter words will not be used as
            synchronization points (default 5).
        minCorrelation: float, optional
            Minimum correlation factor, between 0 and 1 (default 0.9999).
        minWordsSim: float, optional
            Minimum words similarity to be used as synchronization points,
            between 0 and 1 (default 0.6).
        minEffort: float, optional
            Controls when synchronization should be stopped, between 0 and
            1 (default 0.5).
        outTimeOffset: float, optional
            Add constant offset to output subtitles, in seconds (default 0).
        overwrite: bool, optional
            Whether to overwrite existing output files. If not set, output file
            name will be suffixed with number if needed, to avoid overwritting
            (default `False`).
        """
        for key, val in kw.items():
            if key not in self._options:
                raise TypeError("Unexpected keyword argument '{}'".format(key))
            self._options[key] = val

    def synchronize(self, tasks, *, timeout=None, interactive=False):
        """Start task[s] synchronization.

        Parameters
        ----------
        tasks: SyncTask or iterable of SyncTask
            Single or several synchronization tasks.
        timeout: float or None, optional
            How often to call `onJobUpdate` callback, in seconds (if
            registered). `None` to not call it at all.
        interactive: bool, optional
            In interactive, tasks subtitles are not saved automatically
            (`minEffort` and task `out` field are ignored) and user is expected
            to save it manually either with `saveSynchronizedSubtitles` or
            `getSynchronizedSubtitles`.

        Notes
        -----
        Synchronization status changes are notified with callbacks registered
        in constructor.
        `onFinish` is called only when `tasks` is iterable (as oposed to single
        `SyncTask` object).
        """
        if self.isRunning():
            raise RuntimeError('Another synchronization in progress')

        logger.debug('synchronization options: %s', self._options)

        self._terminated = False
        if isinstance(tasks, Iterable):
            tasks = list(tasks)
            for task in tasks:
                self.validateTask(task, interactive=interactive)

            for task in tasks:
                if task.out:
                    task.out.linkedSavedPath = None
                    task.out.linkedSkipped = False
            self._queue = tasks
            self._thread = threading.Thread(
                    target=self._run,
                    args=(tasks, timeout, interactive),
                    name='Synchronizer')
        else:
            self.validateTask(tasks, interactive=interactive)
            self._thread = threading.Thread(
                    target=self._runTask,
                    args=(tasks, timeout, interactive),
                    name='Synchronizer')
        self._thread.start()

    def finishCurrent(self, task, save=False):
        """Request an action for this exact task, never its successor."""
        with self._actionLock:
            if self._terminated or self._activeTask is not task or not self._acceptAction or self._action:
                return False
            self._action = 'save' if save else 'skip'
            self._semaphore.release()
            return True

    def terminate(self):
        """Terminate running synchronization.

        Does nothing if synchronization is not running.
        """
        if self.isRunning():
            self._terminated = True
            self._semaphore.release()

    def isRunning(self):
        """Check if synchronization is running.

        Returns
        -------
        bool
        """
        return self._thread and self._thread.is_alive()

    def wait(self):
        """Block until synchronization ends.

        Returns
        -------
        bool
            `True` if synchronization finished (either successfully or not),
            `False` if it was terminated with `SyncController.terminate`.
        """
        if self._thread:
            self._thread.join()
        return not self._terminated

    def getStatus(self):
        """Return current synchronization status.

        Returns
        -------
        SyncStatus or None
        """
        return self._sync and self._sync.getStatus()

    def getProgress(self):
        """Return synchronization progress.

        Returns
        -------
        float or None
            Progress of currently processed `SyncTask`, between 0 and 1.
            `None` if no task was run.
        """
        return self._sync and self._sync.getProgress()

    def getSynchronizedSubtitles(self):
        if self._sync is None:
            raise RuntimeError('Subtitles not synchronized')
        return self._sync.getSynchronizedSubtitles()

    def saveSynchronizedSubtitles(self, path=None, task=None):
        """Save synchronized subtitles.

        Parameters
        ----------
        path: str, optional
            Path to output subtitles.
        task: SyncTask, optional
            `out` field of task will be used as output description.

        Notes
        -----
        At least one parameter must be set. Subtitles will be saved in `path` or
        in `task`.out.path if `path` is not set. `task`.out character encoding
        and framerate will be used, if set.
        """
        if not path and not task:
            raise RuntimeError('At least one of the following arguments must be set: path or task')

        subs = self.getSynchronizedSubtitles()
        offset = self._options.get('outTimeOffset')
        if offset:
            logger.info('adjusting timestamps by offset %.3f', offset)
            subs.shift(s=offset)

        enc = (task and task.out and task.out.enc) \
                or self._options.get('outputCharEnc') \
                or (task and task.sub and task.sub.enc) or 'UTF-8'

        return subs.save(path=path or task.getOutputPath(),
                encoding=enc,
                fps=task and task.out and task.out.fps,
                overwrite=self._options.get('overwrite'))

    def validateTask(self, task, *, interactive=False):
        """Check if task is properly defined.

        Parameters
        ----------
        task: SyncTask
            Task to validate.
        interactive: bool, optional
            For interactive synchronization `out` will not be vaildated.

        Raises
        ------
        Error
            Invalid task.
        KeyError or Exception
            Invalid `task`.out.path pattern.
        """
        sub, ref, out = task.sub, task.ref, task.out
        if sub is None or not sub.path or sub.no is None:
            raise Error('subtitles not set', task=task)
        if ref is None or not ref.path or ref.no is None:
            raise Error('reference file not set', task=task)
        if not interactive and (out is None or not out.path):
            raise Error('output path not set', task=task)
        if not interactive:
            out.validateOutputPattern()

    def appendTasks(self, tasks, installRows):
        """Append validated tasks while the batch still accepts work."""
        for task in tasks:
            self.validateTask(task)
        with self._queueLock:
            if self._queue is None or self._terminated:
                return False
            for task in tasks:
                if task.out:
                    task.out.linkedSavedPath = None
                    task.out.linkedSkipped = False
            installRows()
            self._queue.extend(tasks)
            return True

    def _run(self, tasks, timeout, interactive):
        try:
            no = 0
            while True:
                with self._queueLock:
                    if self._terminated or no >= len(tasks):
                        self._queue = None
                        break
                    task = tasks[no]
                logger.info('running task %i/%i: %r', no, len(tasks), task)
                self._runTask(task, timeout, interactive)
                no += 1

        except Exception as err:
            logger.warning('%r', err, exc_info=True)
            self._onError(None, 'core', err)

        finally:
            with self._queueLock:
                self._queue = None
            logger.info('synchronization finished')
            self._onFinish(self._terminated)

    def _runTask(self, task, timeout, interactive):
        originalRef = task.ref
        sync = None
        status = None
        path = None
        succeeded = False
        action = None
        failed = False
        phaseTime = time.monotonic()

        def phase(name):
            nonlocal phaseTime
            now = time.monotonic()
            logger.info('task phase %s (previous phase %.3fs)', name, now - phaseTime)
            self._onJobPhase(task, name, now - phaseTime)
            phaseTime = now

        with self._actionLock:
            self._activeTask = task
            self._action = None
            self._acceptAction = not interactive
        try:
            from .synchronizer import Synchronizer
            self._onJobStart(task)
            phase('initializing')
            if isinstance(task.ref, LinkedRef):
                if getattr(task.ref.sourceOutput, 'linkedSkipped', False):
                    with self._actionLock:
                        self._action = 'skip'
                    task.dependencySkipped = True
                    logger.info('Skipping task because its source was skipped: %r', task)
                    return
                task.ref = task.ref.resolve()
                if task.ref.path == task.sub.path and task.ref.no == task.sub.no:
                    raise Error("Linked reference is the input subtitle itself")
            self._sync = sync = Synchronizer(task.sub, task.ref)
            sync.onUpdate = self._semaphore.release
            sync.onError = lambda src, err: self._onError(task, src, err)
            sync.init(self._options, runCb=lambda: not self._terminated and self._action != 'skip')
            if not self._terminated and self._action != 'skip':
                sync.start()
                self._onJobInit(task)
                phase('synchronizing')
                status = sync.getStatus()
                minEffort = self._options.get('minEffort', 1.0)
                lastTime = time.monotonic() - (timeout or 0)
                while not self._terminated and not self._action and sync.isRunning() \
                        and (interactive or minEffort >= 1.0 or status.effort < minEffort):
                    self._semaphore.acquire(timeout=timeout)
                    status = sync.getStatus()
                    if timeout is not None and time.monotonic() - lastTime >= timeout:
                        lastTime = time.monotonic()
                        self._onJobUpdate(task, status)
        except Exception as err:
            failed = True
            if self._action != 'skip' and not self._terminated:
                logger.warning('%r', err, exc_info=True)
                self._onError(task, 'core', err)
        finally:
            with self._actionLock:
                self._acceptAction = False
                action = self._action
            try:
                if sync is not None:
                    phase('stopping')
                    sync.stop(force=True)
                    status = sync.getStatus()
                    succeeded = bool(not failed and not self._terminated and action != 'skip' and status and status.correlated)
                    if not interactive and succeeded and task.out:
                        phase('saving')
                        if not self._terminated:
                            path = self.saveSynchronizedSubtitles(task=task)
                        else:
                            succeeded = False
            except Exception as err:
                succeeded = False
                if action != 'skip' and not self._terminated:
                    logger.warning('%r', err, exc_info=True)
                    self._onError(task, 'core', err)
            finally:
                if task.out:
                    task.out.linkedSavedPath = path if succeeded else None
                    task.out.linkedSkipped = action == "skip"
                if isinstance(originalRef, LinkedRef) and task.ref is originalRef:
                    task.linkBlocked = True
                self._onJobAction(task, action)
                self._onJobEnd(task, status, SyncJobResult(succeeded, self._terminated, path))
                try:
                    if sync is not None:
                        phase('cleanup')
                        sync.destroy()
                finally:
                    phase('finished')
                    with self._actionLock:
                        self._activeTask = None
                    logger.info('task finished %r', task)
