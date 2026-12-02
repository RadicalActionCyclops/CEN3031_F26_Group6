import { useCallback, useEffect, useState } from 'react'
import { api } from '../../api/client'
import CreatePost from './CreatePost'

export default function Feed({
    userId,
    endpoint = '/community/posts',
    title = 'Community Feed',
    createHeading = 'Share with the community',
    placeholder = 'Write a post to the UF community...',
}) {
    const [posts, setPosts] = useState([])
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState('')
    const [editingPostId, setEditingPostId] = useState(null)
    const [editedContent, setEditedContent] = useState('')
    const [editError, setEditError] = useState('')
    const [savingEdit, setSavingEdit] = useState(false)
    const [deletingPostId, setDeletingPostId] = useState(null)

    // Fetches the latest posts from the backend.
    const loadPosts = useCallback(async () => {
        setError('')
        try {
            const data = await api.get(endpoint)
            setPosts(data)
        } catch (requestError) {
            setError(requestError.message || 'Unable to load community posts.')
        } finally {
            setLoading(false)
        }
    }, [endpoint])

    // Load the feed when the component first appears.
    useEffect(() => {
        loadPosts()
    }, [loadPosts])

    // Add newly published posts to the top of the feed without reloading everything.
    function handleCreated(post) {
        setPosts(currentPosts => [post, ...currentPosts])
    }

    // Populate the editor with the selected post's current content.
    function handleEdit(post) {
        setEditingPostId(post.id)
        setEditedContent(post.content)
    }

    // Discard changes and close the editor.
    function handleCancelEdit() {
        setEditingPostId(null)
        setEditedContent('')
    }

    // Save changes to a post owned by the current user.
    async function handleSave(postId) {
        const originalPost = posts.find(post => post.id === postId)
        // Trim surrounding whitespace, except for leading tabs.
        const trimmedContent = editedContent.replace(/^(?:[^\S\t])+/u, '').trimEnd()

        if (!trimmedContent) {
            setError('Post cannot be empty.')
            return
        } else if (!originalPost || trimmedContent === originalPost.content.replace(/^(?:[^\S\t])+/u, '').trimEnd())
            return

        setSavingEdit(true)

        try {
            const updatedPost = await api.patch(
                `${endpoint}/${postId}`,
                { content: trimmedContent }
            )

            // Replace the old post in the feed with the updated response.
            setPosts(currentPosts =>
                currentPosts.map(post =>
                    post.id === postId ? updatedPost : post
                )
            )

            handleCancelEdit()
            setError('')
        } catch (requestError) {
            setError(requestError.message || 'Unable to update post.')
        } finally {
            setSavingEdit(false)
        }
    }

    // Delete a post after the user confirms the action.
    async function handleDelete(postId) {
        if (!window.confirm('Are you sure you want to delete this post?'))
            return

        setDeletingPostId(postId)

        try {
            await api.delete(`${endpoint}${postId}`)

            // Remove the deleted post from the feed without another API request.
            setPosts(currentPosts =>
                currentPosts.filter(post => post.id !== postId)
            )

            setError('')
        } catch (requestError) {
            setError(requestError.message || 'Unable to delete post.')
        } finally {
            setDeletingPostId(null)
        }
    }

    return (
        <div className="community-feed">
            <CreatePost
                onCreated={handleCreated}
                endpoint={endpoint}
                heading={createHeading}
                placeholder={placeholder}
            />

            <section className="panel">
                <h2>{title}</h2>

                {loading && <p>Loading posts...</p>}

                {error && (
                    <p className="error" role="alert">{error}</p>
                )}

                {!loading && !error && posts.length === 0 && (
                    <p className="hint">
                        No posts yet. Be the first to share something!
                    </p>
                )}

                {posts.map(post => (
                    <article className="community-post" key={post.id}>
                        <h3>{post.author_name}</h3>
                        <p className="hint">
                            {/* TODO: Backend currently does not return timezone information,
                                despite API calls specifying UTC.
                                Until a proper fix can be made, timestamps are appended with 'Z'.
                                This ensures the browser knows to convert to local time. */}
                            Posted at {new Date(post.created_at + 'Z').toLocaleString()}
                            {new Date(post.updated_at + 'Z').getTime() !== new Date(post.created_at + 'Z').getTime() && (
                                <> (Edited at {new Date(post.updated_at + 'Z').toLocaleString()})</>
                            )}
                        </p>

                        {editingPostId === post.id ? (
                            <textarea
                                value={editedContent}
                                onChange={event => setEditedContent(event.target.value)}

                                //  Override default browser Tab key behavior to facilitate paragraph indentations.
                                //  TODO: Functionality currently breaks Ctrl+Z (undo)/Ctrl+Y (redo) behavior. Find a way to fix.
                                onKeyDown={event => {
                                    if (event.key === 'Tab') {
                                        event.preventDefault()

                                        const textarea = event.currentTarget
                                        const start = textarea.selectionStart
                                        const end = textarea.selectionEnd

                                        if (event.shiftKey) { // Delete preceding tab when Shift+Tab is pressed.
                                            if (start > 0 && editedContent[start - 1] === '\t' && start === end) {
                                                textarea.setRangeText('', start - 1, start, 'end')
                                                setEditedContent(textarea.value)
                                            }
                                        } else { // Insert tab at the cursor or replace selected text.
                                            textarea.setRangeText('\t', start, end, 'end')
                                            setEditedContent(textarea.value)
                                        }
                                    }
                                }}

                                maxLength={5000}
                                rows={5}
                            />
                        ) : (
                                <p className="post-content">{post.content}</p>
                        )}

                        {post.user_id === userId && (
                            <div>
                                {editingPostId === post.id ? (
                                    <>
                                        <button
                                            type="button"
                                            onClick={() => handleSave(post.id)}
                                            disabled={savingEdit || editedContent.replace(/^(?:[^\S\t])+/u, '').trimEnd()
                                                === post.content.replace(/^(?:[^\S\t])+/u, '').trimEnd()}
                                        >
                                            {savingEdit ? 'Saving...' : 'Save'}
                                        </button>
                                        <button
                                            type="button"
                                            onClick={handleCancelEdit}
                                        >
                                            Cancel
                                        </button>
                                    </>
                                ) : (
                                        <>
                                            <button
                                                type="button"
                                                onClick={() => handleEdit(post)}
                                            >
                                                Edit
                                            </button>
                                            <button
                                                type="button"
                                                onClick={() => handleDelete(post.id)}
                                                disabled={deletingPostId === post.id}
                                            >
                                                {deletingPostId === post.id ? 'Deleting...' : 'Delete'}
                                            </button>
                                        </>
                                )}
                            </div>
                        )}
                    </article>
                ))}
            </section>
        </div>
    )
}