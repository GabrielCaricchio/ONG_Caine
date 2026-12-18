// Responsabilidade da pasta: define as telas acessadas pelas rotas da aplicação.
// Responsabilidade: lista projetos públicos e oferece edição administrativa.

import { useEffect, useRef, useState } from 'react';
import ProjectForm from '../components/ProjectForm';
import { ROUTES } from '../config/siteConfig';
import { useAdminAuth } from '../context/AdminAuthContext';
import { usePreferences } from '../hooks/usePreferences';
import {
  createAdminProject,
  deleteAdminProject,
  fetchAdminProjects,
  fetchPublicProjects,
  getTranslatedApiError,
  updateAdminProject,
} from '../services/api';
import '../styles/pages.css';

// Carrega projetos conforme perfil e gerencia fallback e alterações administrativas.
export default function Projetos() {
  const { t } = usePreferences();
  const { adminKey, isAdmin } = useAdminAuth();
  const copy = t.projetos;

  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [usingFallback, setUsingFallback] = useState(false);
  const [editingProject, setEditingProject] = useState(null);
  const [confirmingDeleteId, setConfirmingDeleteId] = useState(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');
  const frontsFallbackRef = useRef(copy.fronts);

  useEffect(() => {
    frontsFallbackRef.current = copy.fronts;
  }, [copy.fronts]);

  useEffect(() => {
    let active = true;
    const request = isAdmin ? fetchAdminProjects(adminKey) : fetchPublicProjects();
    request
      .then((data) => {
        if (!active) return;
        setProjects(Array.isArray(data?.items) ? data.items : []);
        setUsingFallback(false);
        setActionError('');
      })
      .catch(() => {
        if (!active) return;
        setProjects(
          frontsFallbackRef.current.map((front, index) => ({
            id: `fallback-${index}`,
            title: front.title,
            tag: front.tag,
            description: front.text,
            status: 'active',
            display_order: index + 1,
          }))
        );
        setUsingFallback(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [isAdmin, adminKey]);

// Cria ou atualiza o projeto em edição e sincroniza a lista local com a resposta da API.
  const handleSaveProject = async (payload) => {
    setBusy(true);
    setActionError('');
    try {
      if (editingProject) {
        const updated = await updateAdminProject(editingProject.id, payload, adminKey);
        setProjects((prev) =>
          prev.map((item) => (item.id === editingProject.id ? updated : item))
        );
        setEditingProject(null);
      } else {
        const created = await createAdminProject(payload, adminKey);
        setProjects((prev) => (usingFallback ? [created] : [...prev, created]));
        setUsingFallback(false);
      }
      return true;
    } catch (err) {
      setActionError(getTranslatedApiError(err, t, 'projetos', copy.errAction));
      return false;
    } finally {
      setBusy(false);
    }
  };

// Remove o projeto informado e limpa a edição ativa quando ela se referia ao item removido.
  const handleDeleteProject = async (projectId) => {
    setBusy(true);
    setActionError('');
    try {
      await deleteAdminProject(projectId, adminKey);
      setProjects((prev) => prev.filter((item) => item.id !== projectId));
      if (editingProject?.id === projectId) {
        setEditingProject(null);
      }
      setConfirmingDeleteId(null);
    } catch (err) {
      setActionError(getTranslatedApiError(err, t, 'projetos', copy.errAction));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <section className="pg-hero">
        <div className="container">
          <p className="eyebrow">{copy.eyebrow}</p>
          <h1 className="pg-title">{copy.title}</h1>
          <p className="pg-lead">{copy.lead}</p>
        </div>
      </section>

      <section className="pg-section">
        <div className="container">
          {loading ? (
            <p className="pg-empty">{copy.loading}</p>
          ) : projects.length === 0 ? (
            <p className="pg-empty">{copy.empty}</p>
          ) : (
            <div className="pg-grid">
              {projects.map((project) => (
                <article key={project.id || project.title} className="pg-card pg-card--soft">
                  <div className="pg-card__meta">
                    <p className="eyebrow">{project.tag}</p>
                    {isAdmin && (
                      <span
                        className={`pg-badge${
                          project.status === 'archived' ? ' pg-badge--muted' : ' pg-badge--ok'
                        }`}
                      >
                        {project.status === 'archived' ? copy.statusArchived : copy.statusActive}
                      </span>
                    )}
                  </div>
                  <h2>{project.title}</h2>
                  <p>{project.description || project.text}</p>

                  {isAdmin && !String(project.id || '').startsWith('fallback-') && (
                    <div className="pg-inline-actions">
                      <button
                        type="button"
                        className="btn btn--blue btn--sm"
                        onClick={() => setEditingProject(project)}
                        disabled={busy}
                      >
                        {copy.editBtn}
                      </button>
                      {confirmingDeleteId === project.id ? (
                        <>
                          <button
                            type="button"
                            className="btn btn--red btn--sm"
                            onClick={() => handleDeleteProject(project.id)}
                            disabled={busy}
                          >
                            {copy.confirmActionBtn}
                          </button>
                          <button
                            type="button"
                            className="btn btn--blue btn--sm"
                            onClick={() => setConfirmingDeleteId(null)}
                            disabled={busy}
                          >
                            {copy.cancelActionBtn}
                          </button>
                        </>
                      ) : (
                        <button
                          type="button"
                          className="btn btn--red btn--sm"
                          onClick={() => setConfirmingDeleteId(project.id)}
                          disabled={busy}
                        >
                          {copy.deleteBtn}
                        </button>
                      )}
                    </div>
                  )}
                </article>
              ))}
            </div>
          )}

          {isAdmin && (
            <div className="pg-admin-panel">
              <h2>{copy.adminSectionTitle}</h2>
              {actionError && (
                <p className="pg-alert" role="alert">
                  {actionError}
                </p>
              )}
              <ProjectForm
                key={editingProject?.id || 'new'}
                initialProject={editingProject}
                onSave={handleSaveProject}
                onCancel={() => setEditingProject(null)}
                copy={copy}
                busy={busy}
                idPrefix="projetos-inline"
              />
            </div>
          )}

          <div className="pg-actions">
            <a className="btn btn--navy" href={`#${ROUTES.comoAjudar}`}>
              {copy.btnPix}
            </a>
            <a className="btn btn--red" href={`#${ROUTES.contato}`}>
              {copy.btnVolunteer}
            </a>
          </div>
        </div>
      </section>
    </>
  );
}
