// eslint-disable-next-line import/no-extraneous-dependencies
import "@livekit/components-styles";
import type { Language } from 'src/sections/auth/firebase/registration/copy';
import type { InterviewSession } from '../interview/api';
import { startInterview } from '../interview/api';
import {createGlobalStyle} from 'styled-components';
// eslint-disable-next-line import/no-extraneous-dependencies
import {useState, useEffect, useCallback, useRef} from 'react';
// eslint-disable-next-line import/no-extraneous-dependencies
import {LiveKitRoom, BarVisualizer, useVoiceAssistant} from "@livekit/components-react";
import { Room } from "livekit-client";

import Box from '@mui/material/Box';
import {useTheme} from "@mui/material/styles";

import {DashboardContent} from 'src/layouts/dashboard';

import {Layout} from '../layout';
import {ChatVideo} from "../chat-video";
import {MatchMaking} from "../match-making";
import {UserProfile} from "../user-profile";
import {WaliCreateView} from "../wali-create-view";
import {LivekitRoomContent} from "../livekit-room-content";
import {AnimateLogo1, AnimateLogo2} from "../../../components/animate";
import { MatchSummaryWidget } from '../match-summary-widget';
import { UserStatistics } from '../user-statistics';
import { UserSettings } from '../user-settings';

// ----------------------------------------------------------------------

export type LikekitTokenResponse = Pick<InterviewSession, "accessToken" | "url">;

export function AssistantView() {
  const [session, setSession] = useState<InterviewSession | null>(null);
  const [starting, setStarting] = useState(false);
  const [failed, setFailed] = useState(false);
  const busy = useRef(false);

  const [openMatchMakingModal, setOpenMatchMakingModal] = useState(false);
  const [openMyProfileModal, setOpenMyProfileModal] = useState(false);
  const [openChatVideoModal, setOpenChatVideoModal] = useState(false);
  const [questionId, setQuestionId] = useState<string>();
  const [openWaliCreateView, setOpenWaliCreateView] = useState(false);
  const [openUserStatistics, setOpenUserStatistics] = useState(false);
  const [openUserSettings, setOpenUserSettings] = useState(false);
  const [room] = useState(() => new Room());

  const handleOpenMatchMaking = useCallback(() => {
    setOpenMatchMakingModal(true)
  }, [])

  const handleCloseMatchMaking = useCallback(() => {
    setOpenMatchMakingModal(false)
  }, [])

  const handleOpenChatVideo = useCallback(() => {
    setOpenChatVideoModal(true)
  }, [])

  const handleCloseChatVideo = useCallback(() => {
    setOpenChatVideoModal(false)
  }, [])

  const handleOpenMyProfile = useCallback((id?: string) => {
    setQuestionId(id);
    setOpenMyProfileModal(true)
  }, [])

  const handleOpenWaliCreateView = useCallback(() => {
    setOpenWaliCreateView(true)
  }, [])

  const handleCloseMyProfile = useCallback(() => {
    setOpenMyProfileModal(false)
  }, [])

  const handleCloseWaliCreateView = useCallback(() => {
    setOpenWaliCreateView(false)
  }, [])

  const handleOpenUserStatistics = useCallback(() => {
    setOpenUserStatistics(true)
  }, [])

  const handleCloseUserStatistics = useCallback(() => {
    setOpenUserStatistics(false)
  }, [])

  const handleOpenUserSettings = useCallback(() => {
    setOpenUserSettings(true)
  }, [])

  const handleCloseUserSettings = useCallback(() => {
    setOpenUserSettings(false)
  }, [])

  const handleConnect = useCallback(async (language: Language) => {
    if (busy.current || session) return;
    busy.current = true;
    setStarting(true);
    setFailed(false);
    try {
      setSession(await startInterview(language));
    } catch {
      setFailed(true);
    } finally {
      busy.current = false;
      setStarting(false);
    }
  }, [session]);

  useEffect(() => {
    const handleDisconnected = () => setSession(null);
    room.on('disconnected', handleDisconnected);
    return () => { room.off('disconnected', handleDisconnected); };
  }, [room]);

  return (
    <DashboardContent
      maxWidth={false}
      sx={{display: 'flex', flex: '1 1 auto', flexDirection: 'column', padding: 0}}
      id="root"
    >
      <LiveKitRoom
        room={room}
        serverUrl={session?.url}
        token={session?.accessToken}
        connect={Boolean(session)}
        onError={() => { setFailed(true); setSession(null); }}
        audio
        style={{display: "contents"}}
      >
        <Box sx={{
          m: 3,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          alignItems: 'center',
          gap: 3
        }}>
          <SimpleVoiceAssistant/>
        </Box>

        <Layout
          sx={{
            minHeight: 0,
            flex: '1 1 0',
            borderTopLeftRadius: 32,
            borderTopRightRadius: 32,
            position: 'relative',
            bgcolor: 'background.paper',
            boxShadow: (theme) => theme.customShadows.card,
          }}
          slots={{
            main: (
              <>
                <LivekitRoomContent
                  session={session}
                  starting={starting}
                  failed={failed}
                  onOpenMatchMaking={handleOpenMatchMaking}
                  onOpenMyProfile={handleOpenMyProfile}
                  onOpenChatVideo={handleOpenChatVideo}
                  onOpenWaliCreateView={handleOpenWaliCreateView}
                  onOpenUserStatistics={handleOpenUserStatistics}
                  onOpenUserSettings={handleOpenUserSettings}
                  onConnect={handleConnect}
                />
                <Box sx={{
                  px: 3,
                  mt: 4,
                  mb: 3,
                  visibility: openMyProfileModal ? 'hidden' : 'visible',
                  opacity: openMyProfileModal ? 0 : 1,
                  transition: 'opacity 0.2s ease-out'
                }}>
                  <MatchSummaryWidget/>
                </Box>
              </>
            ),
          }}
        />
      </LiveKitRoom>
      <Box sx={{ width: '50%', maxWidth: { sm: 600 }, mx: 'auto'}}>
        {openChatVideoModal && <ChatVideo isOpen onClose={handleCloseChatVideo} />}
        <MatchMaking isOpen={openMatchMakingModal} onClose={handleCloseMatchMaking}/>
        <UserProfile questionId={questionId} isOpen={openMyProfileModal} onClose={handleCloseMyProfile}/>
        <WaliCreateView isOpen={openWaliCreateView} onClose={handleCloseWaliCreateView}/>
        <UserStatistics isOpen={openUserStatistics} onClose={handleCloseUserStatistics}/>
        <UserSettings isOpen={openUserSettings} onClose={handleCloseUserSettings}/>
      </Box>
    </DashboardContent>
  );
}

function SimpleVoiceAssistant() {
  const {state, audioTrack} = useVoiceAssistant();
  const theme = useTheme();


  const GlobalStyles = createGlobalStyle`
  html {
    --lk-va-bar-bg: ${theme.palette.primary.light};
    --lk-fg: ${theme.palette.primary.main};
  }
`;

  return (
    <>
      <GlobalStyles />
      {["disconnected", "connecting", "initializing"].includes(state) &&
        <AnimateLogo2 animate={false} size={70}/>}
      {["listening", "thinking", "speaking"].includes(state) && <AnimateLogo1 animate size={70}/>}
      <BarVisualizer state={state} barCount={7} trackRef={audioTrack!} style={{height: "100px"}}/>
    </>
  );
}

