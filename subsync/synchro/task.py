from subsync.synchro.input import SubFile, RefFile, LinkedRef
from subsync.synchro.output import OutputFile
from subsync import utils
from subsync.error import Error
import yaml

__pdoc__ = { 'SyncTaskList': False }


class SyncTask(object):
    """Synchronization task."""

    def __init__(self, sub=None, ref=None, out=None, data=None):
        """
        Parameters
        ----------
        sub: subsync.SubFile or subsync.InputFile or dict
            Input subtitle file description. Proper object instance or `dict`
            with fields same as arguments to `subsync.InputFile`.
        ref: subsync.RefFile or subsync.InputFile or dict
            Reference file description. Proper object instance or `dict` with
            fields same as arguments to `subsync.InputFile`.
        out: subsync.OutputFile or dict
            Output subtitle file description. Proper object instance or `dict`
            with fields same as arguments to `subsync.OutputFile`.
        data: any, optional
            Any user defined data, useful for passing extra information via
            `subsync.SyncController` callbacks.
        """

        if isinstance(sub, dict): sub = SubFile(**sub)
        if isinstance(ref, dict): ref = RefFile(**ref)
        if isinstance(out, dict): out = OutputFile(**out)
        self.sub = sub
        self.ref = ref
        self.out = out
        self.data = data

    def getOutputPath(self):
        return self.out and self.out.getPath(self.sub, self.ref)

    def serialize(self, linkedRow=None):
        res = {}
        if self.sub: res['sub'] = self.sub.serialize()
        if isinstance(self.ref, LinkedRef) and linkedRow is not None:
            res['ref'] = {'linked_task': linkedRow}
        elif self.ref: res['ref'] = self.ref.serialize()
        if self.out: res['out'] = self.out.serialize()
        return res

    def __repr__(self):
        return utils.fmtobj(self.__class__.__name__,
                sub = repr(self.sub),
                ref = repr(self.ref),
                out = repr(self.out),
                )


class SyncTaskList(object):
    def deserialize(data):
        if data is None:
            return []
        if not isinstance(data, list):
            raise Error("Batch file must contain a list of tasks")
        tasks = []
        for row, entry in enumerate(data, 1):
            if not isinstance(entry, dict):
                raise Error("Invalid task at row {}".format(row))
            d = dict(entry)
            ref = d.get('ref')
            if isinstance(ref, dict) and 'linked_task' in ref:
                source = ref['linked_task']
                if set(ref) != {'linked_task'} or type(source) is not int or not 1 <= source < row:
                    raise Error("Invalid linked reference at row {}".format(row))
                parent = tasks[source - 1]
                if not (parent.sub and parent.ref and parent.out and parent.getOutputPath()):
                    raise Error("Incomplete linked source at row {}".format(source))
                d['ref'] = LinkedRef(parent.sub, parent.ref, parent.out)
            tasks.append(SyncTask(**d))
        return tasks

    def load(path):
        with open(path, 'r') as fp:
            data = yaml.safe_load(fp)
        return SyncTaskList.deserialize(data)

    def save(tasks, path):
        data = []
        seen = {}
        for row, task in enumerate(tasks, 1):
            source = None
            if isinstance(task.ref, LinkedRef):
                parent = seen.get(id(task.ref.sourceOutput))
                if parent is None or parent[1].sub is not task.ref.sourceSub:
                    raise Error("Linked reference at row {} must point to an earlier task".format(row))
                source, parentTask = parent
                if not (parentTask.sub and parentTask.ref and parentTask.getOutputPath()):
                    raise Error("Incomplete linked source at row {}".format(source))
                if task.ref.lang != parentTask.sub.lang:
                    raise Error("Source language changed at row {}; recreate the link".format(row))
            data.append(task.serialize(linkedRow=source))
            if task.out:
                seen[id(task.out)] = (row, task)
        with open(path, 'w') as fp:
            yaml.dump(data, fp, default_flow_style=False)
