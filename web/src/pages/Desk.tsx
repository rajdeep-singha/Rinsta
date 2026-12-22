import { useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import { mergeVideoUrl } from "../api";
import ClipEditor from "../components/ClipEditor";
import CutDesk from "../components/CutDesk";
import Highlights from "../components/highlights/Highlights";
import MergeDesk from "../components/MergeDesk";
import StageHead from "../components/StageHead";
import TopBar from "../components/TopBar";
import { useDesk } from "../hooks/useDesk";

export default function Desk() {
  const desk = useDesk();
  const { project, clip, tab, actions } = desk;
  const busy = !!desk.busy;
  const editing = tab === "cut" && desk.editorOpen && !!clip && !!project;
  const [params] = useSearchParams();
  const wantProject = params.get("project") ?? "";
  const wantClip = params.get("clip") ?? "";

  // Arriving from a match screen opens that match, and the clip if one was named.
  useEffect(() => {
    if (wantProject) actions.openProject(wantProject, wantClip);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wantProject, wantClip]);

  function body() {
    if (!project) {
      return (
        <div className="empty">
          <p>No video open yet. Paste a YouTube link or upload a video above.</p>
        </div>
      );
    }
    if (project.status === "downloading") {
      return (
        <div className="empty">
          <p>Downloading {project.title}. The player opens when the file is ready.</p>
        </div>
      );
    }
    if (project.status === "failed") {
      return (
        <div className="empty">
          <p>{project.error || "That video could not be loaded."}</p>
        </div>
      );
    }
    if (tab === "highlights") {
      return (
        <Highlights
          project={project}
          busy={busy}
          events={desk.events}
          coverage={desk.coverage}
          onScorecard={actions.attachScorecard}
          onDetect={actions.detect}
          onJump={actions.jumpTo}
          onAccept={actions.acceptEvent}
        />
      );
    }
    if (tab === "merge") {
      return (
        <MergeDesk
          project={project}
          busy={busy}
          previewUrl={project.merged && desk.mergeStamp ? mergeVideoUrl(project.id, desk.mergeStamp) : ""}
          onOrder={actions.setMergeOrder}
          onMerge={actions.mergeClips}
        />
      );
    }
    return (
      <CutDesk
        project={project}
        videoRef={desk.videoRef}
        activeClipId={editing && clip ? clip.id : ""}
        startText={desk.startText}
        endText={desk.endText}
        busy={busy}
        pendingDelete={desk.pendingDelete}
        onStartText={actions.setStartText}
        onEndText={actions.setEndText}
        onMark={actions.markPlayhead}
        onAdd={actions.addClip}
        onOpen={actions.openClip}
        onRemove={actions.removeClip}
      />
    );
  }

  return (
    <div className="app">
      <TopBar busy={busy} onLink={actions.openLink} onFile={actions.openFile} />

      {desk.error ? <p className="banner error" role="alert">{desk.error}</p> : null}
      {desk.busy ? <p className="banner" role="status">{desk.busy}…</p> : null}

      <div className={editing ? "workspace with-sidebar" : "workspace"}>
        <main className="stage">
          <StageHead
            project={project}
            projects={desk.projects}
            tab={tab}
            onTab={actions.setTab}
            onProject={actions.openProject}
          />
          {body()}
        </main>

        {editing && clip ? (
          <ClipEditor
            clip={clip}
            startText={desk.startText}
            endText={desk.endText}
            exportStamp={desk.exportStamp}
            busy={busy}
            pendingDelete={desk.pendingDelete}
            onSave={actions.saveClip}
            onCut={actions.cutClip}
            onSong={actions.addSong}
            onRemove={actions.removeClip}
            onClose={actions.closeEditor}
          />
        ) : null}
      </div>
    </div>
  );
}
