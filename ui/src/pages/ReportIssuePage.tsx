import { useState } from 'react';
import type { FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { ErrorMessage } from '../components/Feedback';
import { ISSUE_TYPES, issueTypeLabel } from '../format';
import { messageOf } from '../hooks';
import type { IssueType } from '../types';

export function ReportIssuePage() {
  const navigate = useNavigate();
  const [issueType, setIssueType] = useState<IssueType>('pothole');
  const [description, setDescription] = useState('');
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [contact, setContact] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function useMyLocation() {
    navigator.geolocation?.getCurrentPosition(
      (pos) => {
        setLatitude(pos.coords.latitude.toFixed(6));
        setLongitude(pos.coords.longitude.toFixed(6));
      },
      () => setError('Could not read your location. Enter the coordinates instead.'),
    );
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const lat = Number(latitude);
    const lng = Number(longitude);
    if (
      latitude.trim() === '' ||
      longitude.trim() === '' ||
      Number.isNaN(lat) ||
      Number.isNaN(lng)
    ) {
      setError('Enter a latitude and a longitude.');
      return;
    }
    if (lat < -90 || lat > 90 || lng < -180 || lng > 180) {
      setError('Latitude must be between -90 and 90 and longitude between -180 and 180.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.report({
        issue_type: issueType,
        description,
        latitude: lat,
        longitude: lng,
        reporter_contact: contact.trim() === '' ? null : contact.trim(),
      });
      navigate('/issues');
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} aria-labelledby="report-title">
      <h1 id="report-title">Report an issue</h1>
      {error && <ErrorMessage message={error} />}
      <label>
        Type of issue
        <select value={issueType} onChange={(e) => setIssueType(e.target.value as IssueType)}>
          {ISSUE_TYPES.map((t) => (
            <option key={t} value={t}>
              {issueTypeLabel(t)}
            </option>
          ))}
        </select>
      </label>
      <label>
        Description
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          maxLength={2000}
          required
        />
      </label>
      <label>
        Latitude
        <input value={latitude} onChange={(e) => setLatitude(e.target.value)} inputMode="decimal" />
      </label>
      <label>
        Longitude
        <input
          value={longitude}
          onChange={(e) => setLongitude(e.target.value)}
          inputMode="decimal"
        />
      </label>
      <button type="button" onClick={useMyLocation}>
        Use my location
      </button>
      <label>
        Contact for follow-up (optional)
        <input value={contact} onChange={(e) => setContact(e.target.value)} maxLength={200} />
      </label>
      <p>
        Contact details are visible to city staff and removed 90 days after the issue is resolved.
      </p>
      <button type="submit" disabled={busy}>
        Submit report
      </button>
    </form>
  );
}
